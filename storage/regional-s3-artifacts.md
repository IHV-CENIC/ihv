# Regional S3 artifact copies

The existing `ihv-cenic/s3-credentials` Secret authenticates to the public West, Central, and
East S3 endpoints. Each pool has its own `ihv-cenic` bucket. Central and East bucket versioning
read back as `Enabled` after tenant-owned creation on September 30. The East portal still
reported temporary unavailability, but the S3 API accepted the same credential.

The [copy manifest](k8s/regional-s3-artifacts.yaml) has separate Central and East CronJobs. It
copies the Dagster `IHV_UPLOAD/_dagster_artifacts/map-ingestion/compute-logs/` prefix and the
content-addressed approval archives under `IHV/BACKUPS/direct-odm-state/v1/`. Each Job saves
the West source file list at the start and checks an object-count floor. It then copies those
files without deleting destination objects and compares their bytes. The next run includes new
objects that are still present. Bucket versioning retains overwritten objects. It does not by
itself set a retention period. A separate tenant-owned probe read current and older versions in
each bucket, then removed its exact test versions. Both CronJobs are enabled after copy and
destination-only readback passed on October 1.

The [CronJob reliability rules](../k8s/monitoring/ihv-cronjob-alerts.yaml) include both copy
schedules. After they are enabled, the rules alert on a terminal failure, a run near its
deadline, or more than 30 hours without success. Suspension suppresses stale-success alerts.
Suspension does not reset that 30-hour clock. If a CronJob has no recorded success when it is
enabled, the stale alert can fire until its first successful owned Job. Check the live
`status.lastSuccessfulTime` and watch the first scheduled run. The September 30 rule update
loaded in Prometheus: its live rules API listed both regional names in the failure recording
rule, stale-success alert, and near-deadline alert.

The ConfigMap and both CronJobs were applied in the namespace on September 30. Both schedules
were enabled on October 1. Reapply the maintained manifest after changes:

```bash
kubectl apply -f storage/k8s/regional-s3-artifacts.yaml
```

After the first regional copy, run a Job from each CronJob and check its final status and logs.
Run only one copy to a given destination at a time: Use one bounded observation window. A
client wait timeout does not stop a Job. Record its UID and inspect that same Job later. Do not
start a duplicate because a wait expired.

```bash
kubectl -n ihv-cenic create job --from=cronjob/regional-s3-artifacts-central regional-s3-artifacts-central-manual
kubectl -n ihv-cenic create job --from=cronjob/regional-s3-artifacts-east regional-s3-artifacts-east-manual
kubectl -n ihv-cenic wait --for=condition=complete job/regional-s3-artifacts-central-manual --timeout=60s
kubectl -n ihv-cenic wait --for=condition=complete job/regional-s3-artifacts-east-manual --timeout=60s
kubectl -n ihv-cenic logs job/regional-s3-artifacts-central-manual
kubectl -n ihv-cenic logs job/regional-s3-artifacts-east-manual
```

Run the [readback Jobs](k8s/regional-s3-artifacts-readback.job.yaml) after those copies pass.
Each Job configures only its destination S3 endpoint, reads every compute-log object to a
temporary local directory, checks the log count, and checks the SHA-256 digest of each approval
archive. The copy Job compares log bytes with West at copy time. The destination-only Job
proves the copied logs remain readable; its count check does not independently prove their
content hashes. The Jobs use the same credential Secret because it works in all three pools.
Each readback Pod has 1 GiB of temporary space; check log growth before rerunning and increase
the limit if the downloaded history approaches it.

```bash
kubectl create -f storage/k8s/regional-s3-artifacts-readback.job.yaml
kubectl -n ihv-cenic wait --for=condition=complete job/regional-s3-artifacts-readback-central --timeout=60s
kubectl -n ihv-cenic wait --for=condition=complete job/regional-s3-artifacts-readback-east --timeout=60s
kubectl -n ihv-cenic logs job/regional-s3-artifacts-readback-central
kubectl -n ihv-cenic logs job/regional-s3-artifacts-readback-east
```

Enable each daily schedule only after its manual Job and a separate destination-only readback
pass. Check that both buckets still have versioning enabled and that no other copy Job is
active:

```bash
kubectl -n ihv-cenic patch cronjob regional-s3-artifacts-central --type merge -p '{"spec":{"suspend":false}}'
kubectl -n ihv-cenic patch cronjob regional-s3-artifacts-east --type merge -p '{"spec":{"suspend":false}}'
```

## September 30 evidence and limits

West held 17,251 compute-log objects totaling 47,234,723 bytes and two approval archives
totaling 72,089,600 bytes. The two archives passed `rclone check --download` against each
regional copy. A separate East Pod, with only the East endpoint configured, downloaded both
archives and matched each SHA-256 digest to its content-addressed filename. A separate Central
Pod passed the same check. Neither readback Pod configured the West endpoint. A tenant-owned
version probe read both versions of a test object in Central and East, then removed the test
versions. The initial combined log Job was stopped after partial Central progress. The
maintained `regional-s3-artifacts-central-manual-20260930` and
`regional-s3-artifacts-east-manual-20260930` Jobs copied the logs separately. The East Job's
final check found four West objects that appeared during the transfer. The Central check also
reported objects arriving during its transfer. A fixed source file list now defines each run's
copy and check set. A West S3 outage drill has not run. Completed Job logs and status are in
`/tmp/ihv-s3-regional-artifacts-20260930/`.

The S3 Dagster report prefix held 67,057 objects totaling 188,305,559,033 bytes. It is outside
this log and approval schedule. Its independent regional copy remains open, as does the full
East CephFS Dagster receipt and readback. Do not treat these limited S3 copies as full Dagster
artifact recovery or a production failover test.

## October 1 copy and readback

The first log checks failed because new West objects arrived during the transfers. The copy
script now uses one source file list for its copy and byte check. The corrected East run
matched 17,259 compute logs and two approval archives with no differences. The corrected
Central run matched 17,265 compute logs and two archives with no differences.

The first East readback downloaded the logs but rejected valid `.tar` archive names. The fixed
name check accepts a 64-character SHA-256 digest followed by `.tar`. A new East-only Job then
downloaded 17,259 logs and checked both archive hashes. A Central-only Job downloaded 17,265
logs and checked both archive hashes. Each Job configured only its destination endpoint. Both
schedules now have `suspend: false` and a successful CronJob-owned manual run.

## October 7 natural schedule qualification

Fresh metadata verifies scheduled Jobs with matching CronJob owner UIDs and scheduled-time
annotations. The retained October 7 Central Job completed at 05:51:36 UTC. Its logs confirm
22,984 compute-log objects and two approval archives compared with zero differences. The
retained East Job completed at 06:03:21 UTC. Its container logs are unavailable. That Job's
success alone does not supply its original byte-check result.

The next natural Central Job, `regional-s3-artifacts-central-29857297`, starts October 8 at
05:37 UTC and completes successfully. Its logs confirm 24,200 compute-log objects and two
archives compared with zero differences. No manual copy is used for this scheduled-run proof.
The new East daily run is active at the initial capture. It remains outside cleanup.

Separate destination-only readers complete on confirmed Central and East compute. They mount no
production volume and have no API token. Each uses the deployed rclone digest and configures
only its destination endpoint. Central downloads 24,200 logs. East downloads 22,988 logs. Both
readers verify each of the two approval archives against its content-addressed SHA256 filename.
These counts exceed the October 1 readbacks. They qualify additional copied log coverage,
without claiming equal copy times or full West parity in East.

The initial log size checks report 67,109,961 bytes in Central and 63,779,264 bytes in East.
Both fit the unchanged 1 GiB temporary-space bound. The readers use one CPU and 2 GiB memory,
with equal requests and limits. Both buckets report versioning `Enabled` through read-only
backend requests. No object or version is changed by these probes.

The retained Dagster East scheduled copy and its independent 91,688-file byte check passed in
the
[October 7 copy qualification](../tmp/tasks/storage/dagster-startup-isolation.md#october-7-scheduled-copy-qualification).
That record proves its published receipt. The next active Dagster copy remains running. This
check does not claim the earliest successful run across missing historical logs.

Prometheus exposes fresh success-age series for all three schedules below their 30-hour limit.
Its stale-success, failure, and near-deadline rules are loaded and healthy. No active alert
belongs to these three schedules. The failure alert uses a shared failure record, so checking
only rules with literal schedule names would miss it. The corrected inspection checks that
alert directly. Notification delivery is outside this read-only check.

Both temporary reader Jobs, their Pods, and their immutable code ConfigMap are absent after
normal deletion with recorded UID and resource-version preconditions. Production CronJobs,
claims, objects, versions, and active scheduled Jobs remain outside cleanup. The broad report
prefix copy and the West-unavailable read drill remain separate tasks.

Evidence is retained in
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-07-natural-artifact-inspection/`.
The source remains unchanged. The completed aggregate passes 4,639 main tests, eight existing
skips, and 148 Dagster tests. That source gate is reused because only records change here.
Separate formatting, Markdownlint, and prose checks pass. Both independent review axes report
no current-slice blocker. The temporary readers are removed.

## October 9 West-unavailable client test

Central and East each pass full reads of ten sampled compute logs and both approval archives
while the recovery reader blocks West before HTTP transmission. Exact regional version reads
and older disposable versions pass. A separate West client writes and reads during the test.
All six disposable versions are absent after guarded cleanup. This closes the client outage
read test. The broad report copy and production failover remain open. Central self-redirects
remain a maintenance task. See the
[client outage record](../tmp/tasks/storage/recovery/regional-s3-read-drill-2026-10-09.md).

## Report-prefix copy Jobs

The [report copy manifest](k8s/regional-s3-report-copy.job.yaml) defines separate Central and
East Jobs. It uses the existing tenant credential and a pinned rclone image. Each Job selects
only `IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/`. It mounts no production claim and
has no API token. It makes no source write or destination deletion.

Each Job saves one source file list. It checks the selected count and byte total against the
September 30 recovery floor. It then copies those names and compares their full bytes with
West. The comparison must cover every selected name before the Job publishes a completion
record. New names that arrive after the Job saved the list belong to a later run. The list
fixes names, not source versions or one atomic snapshot.

A change to a selected source object can fail the comparison. Keep that failure distinct from
an unavailable storage endpoint.

The Job uses four transfers, bounded multipart buffers, and a 32 MiB/s transfer limit. Full
objects stream through rclone. The 36.5 GB source object does not need local staging. The Job
limits scratch space to 128 MiB for lists and comparison records. Each Job has a 12-hour
execution limit. That limit permits a long data transfer. It is not a client wait period.

Evidence goes to `_backups/dagster-report-copy/v1/<pod-uid>/<region>/`. Each attempt has its
own prefix. The requested ACL is private. Save the Job and Pod UIDs, logs, file list, size
record, and complete comparison record before cleanup. A completion record proves that run's
byte comparison. It does not prove a destination-only restore or a retention period.

Before the initial launch, verify destination versioning, pool headroom, tenant access, and a
bounded transfer with full sample readback. Check that no report-copy Job is active for either
destination. Create the manifest once:

```bash
kubectl --request-timeout=15s create -f storage/k8s/regional-s3-report-copy.job.yaml
kubectl --request-timeout=15s -n ihv-cenic get jobs -l ihv-dagster-report-copy=20261009 -o wide
```

Record each Job UID. Inspect each existing Job after other work. Use at most a 60-second wait
for one observation. A timeout leaves the Job running. Do not create another copy for that
destination while this Job is active.

A terminal failure leaves copied objects and their versions in place. Save its evidence before
planning a retry with a new Job name.

After both initial comparisons pass, use separate destination-only readers. Block West in those
clients and verify the full selected set. Check current and older destination versions. Choose
an update schedule from measured transfer time and source growth. Keep the existing compute-log
and approval schedules separate until qualification of this larger scope passes.
