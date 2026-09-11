# September 11 alert recovery investigation

All times are UTC. Evidence is in `tmp/alerts-20260911/`.

## False PostGIS recoveries

The supplied messages show repeated recovery/failure pairs from 07:08 through 11:57. Prometheus
retained all 301 one-minute samples as firing from 07:00 through 12:00. There were no gaps in
that historical query. Forty current requests, split equally between instant queries and rules,
also agreed that the warning was firing. These observations do not capture the responses seen
by each historical bridge Job.

Both inspected runtime images already had the three-poll recovery delay. Image drift alone was
not the cause. The bridge treated repeated missing instant-query samples as recovery, without
consulting the active rule view. A deterministic replay of that condition made the old
production image send a false recovery while the rule remained firing.

The bridge now checks candidate recoveries against the scoped rule endpoint. Firing and pending
rules block recovery. An unavailable rule endpoint defers recovery and preserves failure state.
The new image passed the same cluster replay without a false recovery. Both replay variants
sent recovery after the simulated rule cleared. All notification sends in the replay were
replaced with an in-memory recorder. No test messages were sent.

This repairs the demonstrated recovery-confirmation defect. It does not establish why the
historical instant-query results differed from retained history. No resource thresholds or
allocations were reduced. Recent database demand still justifies preserving cache capacity.

## InfluxDB write timeout

Watchdog Job `influxdb-watchdog-29818987` reported replication HTTP 500 at 15:07:42. The
standby reported a field-index write lasting 17.446 seconds at 15:01:15. Its exact southeast
RBD image had a two-minute average write latency peak of 7.860 seconds at 15:08. These
measurements support a storage-delay investigation. They do not map the timed-out request to an
individual storage operation.

The 16:07 watchdog passed all ten checks. Replication was caught up, ingestion was current, and
both metadata snapshot copies were verified. This is recovery evidence, not a Ceph repair. The
account cannot read Pod logs in `rook-south-east`. Retain the platform follow-up for backend
and CSI evidence. No data, replicas, or volumes were removed.

## Archive restart

The 15:02 dead-man failure relayed `container-restarts` from the Mac observation at 15:01:39.
After Windscribe was disabled, UniFi Teleport was started. SSH succeeded through its
`192.168.2.6` source address to `192.168.1.200`.

The replay container restart count increased from zero to one. Its 15:01:08 traceback shows
`psycopg2.errors.DeadlockDetected` inside recurring schema initialization. PostgreSQL logs
identify the two conflicting operations: creating `ihv_archive_application_events_time_idx` and
inserting into `ihv_archive.deliveries`. The archive consumer and both brokers stayed up.

Replay initialized the schema on every batch. Health probes also initialized it every thirty
seconds. Even `CREATE INDEX IF NOT EXISTS` acquired a lock that conflicted with active writes.
Schema initialization now runs once at replay startup. Health probes only read the summary.
Startup initialization rolls back deadlocks and retries with fresh connections, up to three
attempts. Connections close after success or failure. Persistent errors still propagate.

The lifecycle regression failed before the change because two batches ran schema changes twice.
Startup, read-only health, deadlock rollback, and bounded retries pass after the fix. The
canonical Mac image also imports all four runtime entrypoints successfully. Its Dockerfile now
copies shared modules to their actual `common` package path.

The new image is `ihv/chirpstack-local-archive:schema-lifecycle-20260911`. Source and Compose
backups remain under `local-archive/backups/20260911-schema-lifecycle` on the Mac. Only the
consumer and replay services were replaced. The brokers and PostgreSQL were preserved.

## Dagster idle run

Run `c74e2c6a-981e-476d-b33a-0f9ce4a1f3b7` failed when execution was interrupted around 16:01.
The executor still considered glasses-photo step
`set_glasses_photo_6808_singular_display_fullPicture_91f439bfe0` active, although its
`STEP_SUCCESS` was stored at 05:56:25. Other steps finished by about 06:07.

This differs from the September 10 missing terminal-event case. The existing health adapter
correctly accepts a successful Job with a persisted terminal step event. The old Pod and step
Job were no longer retained. No replacement run was started.

The production PostgreSQL event store used a zero reread offset. The real Dagster event tailer
reproduced a lost success when an older record became visible after a newer record. A separate
local PostgreSQL replay held the first transaction open, committed the second event, polled,
and then committed the first transaction. Offset zero missed the first event permanently.
Offset 1,000 recovered it on the next poll and did not return duplicate events.

The run launcher now sets `DAGSTER_EXECUTOR_POP_EVENTS_OFFSET=1000` and
`DAGSTER_EXECUTOR_POP_EVENTS_LIMIT=10000`. This uses the existing upstream reread mechanism.
The larger batch keeps the overlap below the batch limit. This mitigates the reproduced
commit-ordering failure. Historical transaction commit times were not retained, so the exact
missed-event cause in this production run remains unproven. Events delayed beyond the
configured ID window still need a broader reconciliation design. Verify the next representative
report.

During rollout, both service containers failed to start on `ry-gpu-15.sdsc.optiputer.net` with
`error reading from server: EOF`. The services now exclude that node. The registry and review
ConfigMap record the evidence and a September 17 review date. This avoids the observed
placement failure and does not claim a node runtime repair.

## Deployment and validation

Cluster build image:
`gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-failure-runtime@sha256:46da8859573574e548c925dfef873f43160f05369c848fa9d0c895a4087116fe`.

The CronJob now uses the current module and copies the complete runtime tree. The first patch
missed the legacy copy path, causing Jobs `29819056` and `29819057` to fail during
initialization. The copy path and Python search path were then corrected. The alert-state
annotation was preserved throughout.

The regression failed before the change. The 19 focused bridge, query, and deployment checks
passed afterward. Cluster replay confirmed false recovery on the old image and no false
recovery on the new image. Genuine recovery passed in both variants.

Scheduled bridge Job `29819065` completed on the new image and reconciled two firing warnings.
The full gate after the bridge change passed 3,228 main tests and 124 Dagster tests. A missing
generated ConfigMap first failed its packaging contract. Regeneration repaired that check. The
later Dagster change passed 15 focused checks, plus 12 exclusion-registry checks. The real
PostgreSQL transaction replay also passed.

Both Dagster Deployments completed their rollout on a different node. The webserver returned
HTTP 200. Its loaded run launcher exposes both event-tailer settings. A read-only replay inside
the deployed image recovered a delayed success and rejected duplicates. The replay used an
isolated ephemeral instance and did not create a production run.

The two failed bridge rollout Jobs were removed after their startup logs were saved. All three
runtime inspection/replay Jobs were also removed. The first inspection Job received resource
ratio admission warnings. Its replacement probes used equal requests and limits.

New scheduled run `298d6b86-4368-4aa3-b8d0-63c0c00d6b44` received both settings and its Pod
succeeded. This proves launcher propagation, but it is not the next representative operator
report. The final Prometheus snapshot contained only the existing PostGIS and standby memory
underuse warnings.

After the Mac rollout, both containers reported healthy with zero restarts. The 16:47:00
watchdog passed every check, including receipt freshness, delivery backlog, and the external
heartbeat. The expected container-replacement observation cleared on that next steady check.
The deployed image ID is
`sha256:01f289b485c245c56df53806ff3d58fb309a883053c372d97877f00ce015b61e`. All three lifecycle
modules match the local source AST. By 16:47:28, the delivery ledger showed five new successful
deliveries to each of InfluxDB, PostgreSQL HTTP, and ThingsBoard since 16:46. No blocked
delivery remained.

The archive-focused suite passed 22 checks. The first aggregate run found an older test
connection without a `close` method. Updating that fixture repaired the contract.

The final authoritative command passed:

```sh
INFLUX_TEST_POSTGRES_BIN=/opt/homebrew/opt/postgresql@18/bin direnv exec . make all
```

It passed formatting, lint, type checks, builds, 3,277 main tests, and 125 Dagster tests. The
log is `tmp/alerts-20260911/make-all-authoritative.log`. A concurrent shared-helper change
required one final generated-ConfigMap refresh before that pass. Unrelated workspace edits were
preserved. The incident record also passed Markdown and prose checks. `git diff --check`
passed. Changes remain uncommitted.
