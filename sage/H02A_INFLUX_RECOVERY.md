# H02A local InfluxDB recovery

The local loader is separate from Sage cloud delivery. A successful cloud readback does not
qualify the local database queue. Keep production Sage and Tracker unchanged during recovery.

The captured backlog recovery passes. All 431,205 originals are accounted for: 110,641 receive
cumulative exact database verification and 320,564 remain archived outside the live window.
These counts do not state a current database point count. The final 8,955-record tail passes.
All 104 fresh observations from 13 independent source events match local values, complete
effective tags and nanosecond timestamps. The queue is empty, helpers are removed, and the
configured rule query works. The database uses qualified `GOGC=50` with unchanged retention,
image, claim and limits. Tracker and forwarder keep their containers. See the
[recovery result](../tmp/tasks/dev/h02a-loader-recovery-2026-11-13/memory-qualification-2026-11-14/recovery.md).

## Preservation requirements

The loader must acknowledge a message only after its complete database write succeeds. A
partial write, rejected point, timeout or lost connection must leave the message
unacknowledged. The broker can redeliver it after the connection closes. A restart alone cannot
qualify recovery.

The current loader image catches database errors and then acknowledges the entire batch. Do not
resume that image against the retained queue. Increasing its memory limit alone does not repair
this behavior. The loader also lacks an explicit consumer prefetch bound.

Keep the original queue, database, bucket retention and claim until the recovery gates pass. Do
not purge queues, acknowledge rejected records or delete storage. Preserve original message
identities, observation timestamps, tags, field types and values. Do not replace observation
times with recovery times. Treat successful partial writes as possible duplicate deliveries.

## Recovery gates

1. Qualify a loader that fails closed on every write error. Bound consumer prefetch, batch size
   and memory. Prove that failed and partial writes cause no acknowledgements. Prove successful
   writes acknowledge only their own batch. Include a connection loss after a successful write.
2. Establish backlog age and storage needs before selecting retention. Queue body size does not
   bound database index, write-ahead log or compaction space. Use a separate synthetic queue
   for failure tests. Any production inspection must preserve delivery state and payloads.
3. Qualify a durable destination for records older than the live bucket permits. Preserve the
   live retention policy or justify a capacity-backed change. A separate recovery bucket still
   shares instance storage. A separate claim must have verified capacity and native placement.
4. Run a bounded native pilot before full replay. Confirm destination identities, timestamps,
   values and completeness before acknowledgement. Measure storage growth and peak memory. Set
   stop limits that preserve disk and operating headroom during writes and compaction.
5. Recover with one owned consumer and bounded batches. Retain durable receipts for every
   admitted batch. Stop on any mismatch, partial write, memory failure or capacity limit.
   Require queue clearance, fresh local readback and stable loader health before completion.

Do not restore two-day retention after importing older records unless those records have a
verified durable destination. Restoring retention can delete the recovered history.

The [exact-base candidate patch](../k8s/patches/waggle-node-influxdb-loader-0.0.1.patch)
addresses acknowledgement failures and adds a prefetch bound. Its
[actual-image tests](../tmp/tasks/dev/h02a-loader-safety-2026-11-13/README.md) pass. This
qualifies the prepared source only. Require exact original and candidate hashes when building
or mounting it. Keep native redelivery, memory, destination and capacity gates required before
rollout.

## Native patch qualification

The November 13 native check passes with the exact patched source and original published image.
Rejected and partial writes remain unacknowledged and redeliver exactly. Successful writes
preserve complete tags, values and timestamps. A controlled disconnect after a write redelivers
the message and replays to one destination point. Native prefetch stays at 250. Measured memory
fits the original 100 MiB limit. All synthetic resources are removed.

This qualifies the stated synthetic workload. The production queue remains untouched, and
backlog preservation, capacity, backfill and fresh ingestion gates stay required. See the
[native qualification](../tmp/tasks/dev/h02a-loader-recovery-2026-11-13/native-qualification.md).

## Queue preservation

The [archive receiver](../k8s/waggle/waggle_queue_archive.py) and
[native agent](../k8s/waggle/waggle_queue_archive_agent.py) preserve original message bodies,
routing metadata and complete AMQP properties. The agent holds at most 250 messages. It
acknowledges them only after a matching permit from the receiver.

The receiver verifies hashes and counts, saves owner-only data and receipt files, fully syncs
file data and syncs every ancestor directory. It verifies readback before permitting an
acknowledgement. Use a private duplex stream for credentials and payloads. Do not put them in
command arguments, logs or saved manifests. Bound transfer size, inactivity and total duration.
Retain the original queue until the corresponding durable archive gate passes.

A transfer can change delivery flags or order. Original bodies and properties remain preserved.
Keep archives until their observations have a verified durable destination. The native pilot
qualifies 25 synthetic messages, including refusal before acknowledgement. It does not qualify
all queued history. See the
[archive qualification](../tmp/tasks/dev/h02a-loader-recovery-2026-11-13/archive-qualification.md).

The complete captured backlog now has a verified durable local archive. Keep every batch and
receipt while recovery or historical checks need them. The original queue object and newer
arrivals are preserved. This passes the preservation gate only. Require real-data backfill,
capacity and fresh ingestion proof before closing recovery. See the
[preservation record](../tmp/tasks/dev/h02a-loader-recovery-2026-11-13/archive-preservation.md).

## Real-data pilot

The real-data pilot verifies 1,000 archived observations against exact stored values, nonempty
source tags and integer nanosecond timestamps. Eight actual-image regressions qualify the
readback checks. Original empty tags remain in the archive. Server-side JSON encoding preserves
string values during CSV transport. True value conflicts still stop recovery.

Check capacity before and after each batch. The pilot projects 2.385 GB of disk use with a
fourfold margin. Stop below 3 GB of disk use and 3 GiB of memory. Preserve the declared 5 GB
claim and existing 4 GiB database limit. Do not change the two-day retention policy. Require
full backfill and fresh ingestion proof before closing recovery. See the
[real-data pilot](../tmp/tasks/dev/h02a-loader-recovery-2026-11-13/real-pilot.md).

## Patched-loader activation

The qualified loader is active with one consumer. The waiting queue is empty at the first
health check. Prefetch and maximum batch size are 250. The published image remains unchanged
and pinned by digest. An immutable ConfigMap mounts the qualified source read-only.

The [deployment overlay](../k8s/patches/waggle-node-influxdb-loader-safety.deployment.json)
contains the source hash, image pin and mount. It does not change replica count. Create the
verified immutable ConfigMap before using the overlay. Require exact source hash
`989fbbcf97c519efd9502fd98d85857fc29ce67e80524c06f30bef64436d2b33`. Preserve existing
credentials, resources, placement, bucket and claim.

Use deployment UID, resource version and complete spec guards for activation. Validate server
admission before mutation. Inspect unknown outcomes before further action. On failure, pause
only the qualified loader and fence delayed requests by advancing the resource version. Verify
API and runtime absence before declaring containment. Do not resume the unsafe original source.
Keep the immutable ConfigMap for the qualified deployment.

Require eligible-history backfill, fresh local readback and stable health before closing
recovery. See the
[activation record](../tmp/tasks/dev/h02a-loader-recovery-2026-11-13/activation.md).

## Storage checks

Read the declared claim capacity and the actual filesystem separately. Local-path storage can
show the underlying host filesystem rather than an enforced per-claim quota. Host free space
alone does not authorize exceeding the claim's declared budget.

Check the StorageClass before planning expansion. Preserve the existing claim UID and data
path. Do not delete and recreate a claim to request more space. Select a supported allocation
or migration path when expansion is unavailable. Verify node placement, backup capacity,
compaction allowance and rollback before a storage change.

## Memory qualification

Use static measurement and source-identity filters before the exact readback transformations.
Preserve complete tags, original values and integer nanosecond timestamps. Do not normalize
conflicts or discard source records to reduce memory use.

The [collection-policy overlay](../k8s/patches/waggle-node-influxdb-gc.statefulset.json) sets
`GOGC=50`. It does not change resources, replica counts, images, storage or retention. Go
collects temporary allocations sooner at the cost of more CPU work. Qualify that tradeoff on
the actual node before accepting replay.

Pause the qualified loader before restarting the database. Verify API and actual runtime
absence. Preserve the controller and claim identities. Guard changes with UID, resource version
and complete spec checks. Keep credentials out of saved request bodies and logs. Wait for HTTP
application health before bucket queries. Require one actual database writer. Resume only the
qualified loader source and bind subsequent checks to the new runtime identities. Preserve the
original forwarder and Tracker containers.

Require read-only exact control records and CPU headroom before replay. Keep the original 3 GB
disk stop, 3 GiB memory stop and 4 GiB hard limit. Also check the new container's lifetime
memory peak. A failed sampler or incomplete measurement window cannot qualify memory. Fence
delayed requests before declaring rollback. Restore only the known collection setting and
verify application health before resuming the safe loader.

## Scheduler stream diagnostics

A subscription stream error does not by itself prove a rule-query error. Keep both checks
separate. Capture the event time, error class and line hash without payloads or credentials.
Capture the scheduler image and subscription target class. Check configured query access, API
and actual runtime state, queue counters and database capacity in the same bounded window.
Preserve failed checks with their scope. Do not change stream timeouts without evidence for a
cause and repair. Do not claim continuous health from one bounded check.

Run the maintained collector for one bounded sample:

```bash
.venv/bin/python -m k8s.waggle.waggle_scheduler_diagnostics --host waggle-dev-node-H02A
```

The collector reads production state without changing settings or creating consumers. It uses
the rule checker's configured credential inside that container. It queries at most one recent
IHV observation. The report contains counts, status codes and runtime identities. It excludes
source values, raw log text, environment values and subscription URLs.

Save the JSON report under `tmp/ihv-health-evidence/` with a new filename. Preserve failed
captures. Exit status zero means the capture is complete. It does not prove that dependencies
are healthy or that a fault is repaired. Check the reported HTTP statuses, data presence, error
classes and queue counters separately.

The default total deadline is 45 seconds. The maximum is 60 seconds. Each request uses the
remaining deadline. The remote HTTP worker also has a 12-second deadline. Missing checks,
failed requests or identity changes produce an incomplete capture. Logs cover ten minutes by
default and at most 1,000 tail lines. This sample does not provide continuous observation or
automatic capture on recurrence. Use `--since-minutes 1440` for a bounded 24-hour retrospective
sample. The 1,000-line and 1 MiB limits still apply. Older logs can be missing.

Inspect `failure_class` and the separate retry-notice count. The upstream scheduler can replace
its reader error with a generic message containing EOF. The `subscription_eof` count identifies
that text, not a proven clean stream close. Goal-stream classification does not prove receipt
of new goals. A retry notice does not prove connection success. Preserve unknown classes. Never
infer rule-query failure from a goals-stream error alone.

## Cloud text readback

Seven cloud text values omit carriage returns that remain exact in the source and local
database. The public Sage backend uses an Influx Go query client. Flux's CSV writer enables
`UseCRLF`, which drops bare CR characters. Go's CSV reader also normalizes CRLF. Together these
steps can explain both retained mismatch forms: six CRLF cases and one bare CR.

Nine synthetic controls and a write-free native IHV control qualify the transport mechanism.
JSON encoding before CSV and decoding afterward preserves both forms. These controls do not
identify the central deployment or prove stored-value loss. The central metrics endpoint
reports its Go runtime only. Verify backend and database images, client version and escaped
values before CSV serialization for the exact original records. Preserve timestamps, metadata,
native types and original text. Require the central backend's full regression suite and
deployed readback before repair. See the
[transport qualification](../tmp/tasks/dev/four-blockers-2026-11-15/central-report.md).

A [source-pinned adapter candidate](patches/beehive-data-api-csv/README.md) now passes the full
upstream suite and race checks. Native synthetic Flux results also pass real Go-client
conversion. The candidate preserves empty strings, numeric types, timestamps and metadata.
Central deployment identity and exact stored-value access remain required before activation.

## Proof boundaries

A broker count does not prove how many points reached the database. A smaller queue does not
prove successful recovery. A log that starts an acknowledgement loop does not prove the whole
batch was acknowledged. Quantify historical loss only from matched source and destination
identities. Retain uncertainty when those receipts are missing.

The
[upstream loader](https://github.com/waggle-sensor/node-influxdb-loader/blob/0.0.1/loader.py)
catches write errors before its acknowledgement loop. The observed image's source must match
that file before using it as runtime evidence. The
[RabbitMQ prefetch guide](https://www.rabbitmq.com/docs/consumer-prefetch) explains consumer
bounds. The
[InfluxDB retention guide](https://docs.influxdata.com/influxdb/v2/reference/internals/data-retention/)
explains how older records become eligible for deletion.

The dated [containment record](../tmp/tasks/dev/h02a-loader-capacity-2026-11-13/README.md)
contains the exact image, native identities, capacity measurements and current recovery state.
