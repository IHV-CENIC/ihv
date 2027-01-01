# Regional S3 artifact copies

The existing `ihv-cenic/s3-credentials` Secret authenticates to the public West, Central, and
East S3 endpoints. Each pool has its own `ihv-cenic` bucket. Central and East bucket versioning
read back as `Enabled` after tenant-owned creation on September 30. The East portal still
reported temporary unavailability, but the S3 API accepted the same credential.

The [copy manifest](k8s/regional-s3-artifacts.yaml) has separate Central and East CronJobs. It
copies the Dagster `IHV_UPLOAD/_dagster_artifacts/map-ingestion/compute-logs/` prefix and the
content-addressed approval archives under `IHV/BACKUPS/direct-odm-state/v1/`. Each Job saves
the West source file list at the start and checks an object-count floor. It then copies those
files without deleting destination objects and compares them. Each night it compares the MD5 of
each compute log from both listings, because each log is far below the multipart size and its
ETag is its MD5. Each Sunday (UTC) it downloads and compares the bytes of every log. It
downloads each approval archive on each run. The next run includes new objects that are still
present. Bucket versioning retains overwritten objects. It does not by itself set a retention
period. A separate tenant-owned probe read current and older versions in each bucket, then
removed its exact test versions. Both CronJobs are enabled after copy and destination-only
readback passed on October 1.

The Central compute-log copy can repair missing objects after a failed S3 PUT reports a
signature error. It uses the run's West inventory and creates only absent keys. Each attempted
write requires byte and privacy checks on the exact destination version. The scheduled Job
still requires the full rclone comparison of both prefixes. The Job retries a failed Pod up to
six times within the 12-hour deadline. The copy skips the objects that already match and
deletes nothing.

The [CronJob reliability rules](../k8s/monitoring/ihv-cronjob-alerts.yaml) include both copy
schedules. After they are enabled, the rules alert on a terminal failure, a run near its
deadline, or more than 30 hours without success. Suspension suppresses stale-success alerts.
Suspension does not reset that 30-hour clock. If a CronJob has no recorded success when it is
enabled, the stale alert can fire until its first successful owned Job. Check the live
`status.lastSuccessfulTime` and watch the first scheduled run. The September 30 rule update
loaded in Prometheus: its live rules API listed both regional names in the failure recording
rule, stale-success alert, and near-deadline alert.

Both CronJobs were applied in the namespace on September 30. Both schedules were enabled on
October 1. Reapply the maintained manifest after changes:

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
archive. The copy Job compares each log with West at copy time. The destination-only Job proves
the copied logs remain readable; its count check does not independently prove their content
hashes. The Jobs use the same credential Secret because it works in all three pools. Each
readback Pod has 1 GiB of temporary space; check log growth before rerunning and increase the
limit if the downloaded history approaches it.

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

## Whole-bucket mirror in East

On December 22 we chose to mirror the whole West `ihv-cenic` bucket in East. That day we made
the private bucket `ihv-cenic-mirror` in the East pool, with versioning `Enabled`, no bucket
policy, and no lifecycle rule. The mirror has its own bucket, because the East `ihv-cenic`
bucket holds objects that only East writes.

The CronJob in [s3-bucket-mirror-east.yaml](k8s/s3-bucket-mirror-east.yaml) runs
[s3_bucket_mirror.sh](recovery/mirror/s3_bucket_mirror.sh) from the `ihv-s3-mirror` image:

1. It stops unless the mirror bucket has versioning `Enabled`.
2. `rclone copy` copies each new or changed West object. It never deletes, so the mirror keeps
   the objects that West deletes. Versioning keeps the older copy of each object that West
   replaces. The copy compares sizes and MD5 ETags. A multipart object has no MD5 ETag, so the
   copy compares only its size.
3. `rclone check --one-way` compares every West object with the mirror. The check lists West
   again after the copy, and West takes new backups and logs in between. So each object that
   the check finds missing, changed, or unread is copied once more, and a second check reads
   only those objects. The run fails on a difference in that second check, or when fewer than
   `MIN_SOURCE_OBJECTS` objects match. On December 29 four Pods of the seed Job failed in a row
   for this reason: each check found 5 to 335 objects that West wrote during the run.

The mirror holds current objects only, not the older versions in West. It writes over HTTPS,
because the traffic crosses regions. To restore, copy the needed keys from `ihv-cenic-mirror`
back to West.

The CronJob stays suspended until a Job from it seeds the mirror. The first copy moves about 21
TiB, so the Job deadline is five days. Later runs copy only new and changed objects.

```bash
kubectl apply -f storage/k8s/s3-bucket-mirror-east.yaml
kubectl -n ihv-cenic create job --from=cronjob/s3-bucket-mirror-east s3-bucket-mirror-east-seed
kubectl -n ihv-cenic patch cronjob s3-bucket-mirror-east --type merge -p '{"spec":{"suspend":false}}'
```

Run the patch only after the seed Job passes.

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
[October 7 copy qualification](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/dagster-startup-isolation.md#october-7-scheduled-copy-qualification).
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
`/Users/josephording/Downloads/ihv/tmp/ihv-health-evidence/2026-10-07-natural-artifact-inspection/`.
The source remains unchanged. The completed aggregate passes 4,639 main tests, eight existing
skips, and 148 Dagster tests. That source gate is reused because only records change here.
Separate formatting and Markdownlint checks pass. Both independent review axes report no
current-slice blocker. The temporary readers are removed.

## October 9 West-unavailable client test

Central and East each pass full reads of ten sampled compute logs and both approval archives
while the recovery reader blocks West before HTTP transmission. Exact regional version reads
and older disposable versions pass. A separate West client writes and reads during the test.
All six disposable versions are absent after guarded cleanup. This closes the client outage
read test. The broad report copy and production failover remain open. Central self-redirects
remain a maintenance task. See the
[client outage record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/recovery/regional-s3-read-drill-2026-10-09.md).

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

## Retained report selection resume

The [Central resume manifest](k8s/regional-s3-report-resume.job.yaml) and
[resume wrapper](scripts/regional_reports/resume_regional_s3_report_copy.sh) reuse the original
immutable report copy script. The wrapper reads the failed Pod's saved name list and size
record from Central. Its expected list hash, count, initial bytes, and original-script hash are
explicit in the manifest. Wrong inputs stop before copy writes. The original copy retains its
image, resource limits, transfer settings, full downloaded comparison, and
completion-publication gate.

The selection contains names, not pinned source versions or an atomic snapshot. A completed
resume still needs separate destination-only readback, report version qualification, and an
update schedule. The Central upload failure cause remains unknown.

A preflight clone sets `RESUME_PREFLIGHT_ONLY=true` and a 180-second Job deadline. It exits
before the first original evidence write after checking both retained input files. Both reads
use verified TLS and bounded rclone transport. The full resume keeps a twelve-hour deadline.
The
[October 10 record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/regional-s3-report-resume-2026-10-10.md)
retains its exact preflight manifest, identities, and launch status.

Keep the original failed Jobs and their available Pods. The October 10 terminal checkpoint
finds both the original East Job and Central resume failed. Check the preflight before any new
resume. Check that the selected destination has no active report copy. Keep further Central
copies on hold for a concrete correction or actionable evidence.

The operations image ships the
[resume wrapper](scripts/regional_reports/resume_regional_s3_report_copy.sh) and the
[original copy script](scripts/regional_reports/copy_regional_s3_reports.sh). The resume Job's
init container copies them from `/opt/ihv/regional-s3/` into two scratch volumes. The wrapper
checks the original script against its pinned SHA-256, so the original script must stay byte
for byte as it ran on October 9. Lint skips that file. Before a new resume, pin an operations
image that holds `/opt/ihv/regional-s3/` in the init container.

## East report batches

The [batch worker](scripts/regional_reports/copy_regional_s3_report_batch.sh) and
[indexed Job](k8s/regional-s3-report-batches.job.yaml) replace one long East copy with bounded
slices of the retained selection. The seed remains 70,221 raw names and the saved initial size
record. Its source Pod UID and list hash are explicit in the manifest. A changed list, size
record, disabled bucket versioning, or invalid index stops before remote writes.

Indexes 0 through 70 select disjoint consecutive slices. Each has 1,000 names except the final
221-name slice. Two workers each use a 16 MiB/s limit. Their configured aggregate target is 32
MiB/s. Duplicate index Pods can briefly overlap. The whole Job keeps a twelve-hour deadline and
zero retries. Each Pod has a three-hour deadline. The pinned image, private ACL, streaming
transfer, existing Secret, and claim-free execution remain. Historical immutable scripts remain
unchanged.

Each batch needs downloaded byte comparison for every exact selected name. Equal counts alone
cannot publish a receipt. Private receipts use
`_backups/dagster-report-batches/v1/<selection-sha256>/batch-<index>/<pod-uid>/east/`. They
retain the raw batch list and comparison record. A failed copy leaves destination data and
versions intact. Current bucket versioning must pass its read-only check before writes.

The operations image ships the batch worker as `/opt/ihv/regional-s3/batch.sh`. The Job's init
container copies it into a scratch volume. Pin an operations image that holds the worker before
the Job runs.

Before the full launch, run one index as a preflight with `BATCH_PREFLIGHT_ONLY=true`. Limit
that Job to five minutes and one completion. Save its native identities and input hashes.
Require exit zero and the no-write marker. Check that no copy remains active for East. Then
create the indexed manifest once. Preserve its UID and inspect that same Job after other work.

The
[execution record](https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv/-/blob/8e4bf64ba8c3/tmp/tasks/storage/regional-s3-report-batches-2026-10-10.md)
tracks validation, preflight, and launch. A completed batch supplies only its own comparison
evidence. The full initial gate requires every index, matching receipts, and exact
whole-selection coverage. Destination-only reads, report version qualification, and a
sustainable update schedule remain separate. Central retries remain held. No batch routes
clients or changes West.

## Full report readback

The [image-backed reader](recovery/mirror/report_readback.py) verifies the complete retained
East report selection. The [Job manifest](k8s/regional-s3-report-readback.job.yaml) uses the
existing Secret and immutable alert-audit backup image with `python3`. Native preflight
qualifies this runtime before full use. No production claim or API token is mounted.

The Job starts `storage.recovery.mirror.report_readback` from `/workspace` in the recovery
image. Publish a new image and update the pin after a source change. Keep the native preflight
gate. Use a distinct preflight Job with `READBACK_MODE=preflight` and a five-minute deadline.
Require native completion, exit zero, the blocked West control, complete selected-name
coverage, and proof readback. Check the original indexed copy's UID and all 71 batch receipts
before the full reader starts.

The full reader pins returned East version IDs for all 70,221 selected names. Sixteen bounded
streams read complete bodies with the same shared 32 MiB/s limit. Every result records a
SHA-256 digest, byte length, ETag, and version ID. Ten natural older versions also receive full
reads. The complete older-version inventory remains with the proof. A failure stops the reader.
Its three-hour deadline and zero retries remain fixed.

The reader rejects West before HTTP transmission. It also rejects other hosts and non-HTTPS
requests. Read operations cannot write reports. A separate publisher can write only its three
exact auxiliary proof keys. The private proof prefix is
`_backups/dagster-report-readback/v1/<selection-sha256>/<pod-uid>/east/` for preflight and full
mode. Resumable mode retains its separate `v2` checkpoint protocol with exact-version
references and `checkpoint.json`. Require complete native success and exact-version readback of
both proof files and the applicable completion or checkpoint record.

This qualifies selected East versions and client recovery reads. It does not establish an
atomic snapshot, current West parity, all historical-version bytes, or an update schedule. Keep
the Central copy and sustainable schedule gates open until their own checks pass.
