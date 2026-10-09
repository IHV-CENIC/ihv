# West primary file migration

Status: incomplete, October 7, 2026. West is the required default for all active primary
storage. Other pools provide mirrors and backups. Periodic backend backup and application
restore qualification remain open under the
[regional storage policy](../../../storage/regional-storage-policy.md). Root
[TODO](../../../TODO.md) owns the implementation tasks.

## Current state

| Data                                               | Current active claim                                      | Required destination                  | Redundancy role                                          |
| -------------------------------------------------- | --------------------------------------------------------- | ------------------------------------- | -------------------------------------------------------- |
| CVAT writable data, keys, and logs                 | `cvat-backend-data-west-v1`, West CephFS, 100 GiB         | Current West primary on `rook-cephfs` | Encrypted versioned snapshots in West, East, and Central |
| Shared IHV media used by CVAT, WebDAV, and sorting | `ihv-data-cephfs-west-v1` for the 14 migrated controllers | New West primary on `rook-cephfs`     | Independent regional copies with separate transfer paths |
| CVAT PostgreSQL                                    | Existing West block claim                                 | Keep current West primary             | Existing East and Pacific database replicas              |

Normal compute placement on West does not move PVC data. CVAT now uses verified West backend
files and shared media. YOLO and SAM3 now reference the same West backend claim. The maintained
Helm deployment supports an existing backend claim and omits creation of the legacy claim when
one is supplied. Earlier Pacific mount failures remain in the historical sections below.

Existing claims remain intact. No empty claim replaces current task data or keys. A claim name,
successful admission, or Bound status does not establish copied bytes or usable reads.

## Earlier preparation and blockers

The October 7 recovery and cutover below supersede these earlier blocker states. Retain the
failed probes as evidence; a later successful mount does not establish the cause of the earlier
CSI failures.

Pacific file consumers are paused at the user's request. Block-only database replicas remain
active. The
[winddown record](../../../k8s/monitoring/incidents/2026-10-04-pacific-cephfs-winddown.md)
contains the original settings and remaining termination work. Studio local bisync and S3
uploads remain independent. This pause does not create or populate West file claims.

Private evidence is in `/tmp/ihv-west-primary-file-migration-20261004/`. The candidates
`cvat-backend-data-west-v1` at 100 GiB and `ihv-data-cephfs-west-v1` at 10 TiB use
`rook-cephfs`. Both candidate definitions passed `kubectl create --dry-run=server` under the
current tenant identity. Neither was provisioned on October 4. The shared-media candidate now
passes fresh write and read checks. The backend candidate remains unprovisioned. Shared-media
source checks and the 14-controller cutover now pass. Notebook shared-media defaults now use
West. CVAT backend recovery and YOLO/SAM3 full-profile acceptance remain unverified.

A directory scan through the existing Ready CVAT server timed out after 15 seconds. It began
with `/home/django/data` and returned no complete inventory. The probe exited 124. This blocks
source qualification for the backend-file copy. Pod readiness does not establish readable
backend files. Find a readable source or verified backup before changing this active claim.

The shared-media copy can use authoritative S3 objects without waiting for Pacific repair.
Inventory the exact required prefixes and source identities first. Do not assume the old
nightly `IHV_UPLOAD` sync includes every sorted or published object needed by current
consumers. Keep private CVAT objects and credential files outside anonymous publication.

## October 5 West qualification and staging

The maintained [candidate manifest](../../../storage/k8s/ihv-data-cephfs-west-pvc.yaml) created
`ihv-data-cephfs-west-v1` with 10 TiB of declared capacity. The
[NRP storage catalog](https://nrp.ai/documentation/userdocs/storage/ceph/) identifies
`rook-cephfs` as US West storage. Tenant admission and provisioning passed. This candidate does
not serve existing consumers.

A fresh Job on `k8s-haosu-15.sdsc.optiputer.net` passed a 1 MiB write, `fsync`, exact SHA-256
readback, and directory listing as UID 1000. A separate read-only Job on
`nautilus-it-cpu11.fullerton.edu` verified the same bytes and directory from a fresh mount.
Both Jobs completed with exit zero. Their CSI events are retained. `statvfs` reports the 10 TiB
quota. This small check does not prove that a complete 8.13 TB copy will fit in the physical
pool.

The initial UID 1000 write failed because the volume root remained UID/GID 0 with mode `0755`.
The requested `fsGroup` did not change that mode. Tenant admission then rejected a `CHOWN`
capability. The successful check used no added capabilities. Its root initializer prepared only
an isolated qualification directory with mode `1777`. The data root ownership stayed unchanged.
Application file permissions still require acceptance before cutover.

The same corrected check reached another West node, `k8s-chase-ci-07.calit2.optiputer.net`. Its
volume attached, but its init container did not start before the 180-second deadline. Events
stopped at image pulling. The failed Pod remains in normal termination. Both later image-only
probes completed using cached images. They do not reproduce the earlier delay. A separate TODO
retains this startup investigation. No node exclusion changed from this observation.

The complete source inventories cover these required paths:

| Source scope                            |   Files |             Bytes |
| --------------------------------------- | ------: | ----------------: |
| `IHV_UPLOAD/` intake                    | 633,308 | 2,202,954,496,196 |
| `IHV/SORTED/` canonical media           | 243,126 | 5,925,964,274,867 |
| Exact `_cvat/` paths referenced by CVAT |     217 |       755,365,180 |
| Total                                   | 876,651 | 8,129,674,136,243 |

All source paths passed normalization, traversal, duplicate, and file-versus-directory checks.
The total leaves 26.1% of the declared claim capacity. Multipart ETags are recorded as source
identities. They are not treated as full-file hashes.

Read-only CVAT SQL returned 414 server-file rows with 217 unique PNG paths. All 217 exact
objects passed authenticated S3 metadata reads. One client-file row remains part of the
separate backend-file recovery. Three cloud-storage resources remain unchanged. Credentials
were not exported into the evidence or scope ConfigMap.

The existing S3 Secret contains a cluster-only endpoint. A local listing through that endpoint
failed. The corrected local inventory used the
[documented public West endpoint](https://nrp.ai/documentation/userdocs/storage/ceph-s3/). An
exploratory whole-bucket listing was stopped and retained as incomplete evidence. The final
intake and sorted listings each completed and were published atomically. The large
`IHV/PUBLISHED` tree has no shared-file reference in this inspected scope and is not copied.

The maintained [staging Job](../../../storage/k8s/west-shared-media-stage.job.yaml) is running
on Haosu. Its immutable scope ConfigMap records the exact CVAT paths and source inventory
hashes. It uses the existing Secret, an immutable rclone image, no API token, and no Pacific
mounts. It preserves the existing Hartford exclusion through the central registry.

The staging Job copied all 217 CVAT files and passed `rclone check --download` with zero
differences. A fresh read-only Pod on Fullerton repeated all 217 downloaded-content checks as
UID 1000, with zero differences and exit zero. Intake and sorted copies are active on separate
paths. Each copy uses `--immutable`, then checks downloaded source content against the local
bytes. No source object is changed or deleted. No old destination is synchronized or replaced.
Complete copy results and final source reconciliation remain open.

Inspect the current Job and its verification phases:

```bash
kubectl -n ihv-cenic get job ihv-west-shared-media-stage-20261005
kubectl -n ihv-cenic logs job/ihv-west-shared-media-stage-20261005
```

Require successful copy and content checks for both remaining prefixes. Compare new source
inventories with the retained identities before accepting the candidate. Reconcile changes
during staging. Verify consumer permissions, file availability, and rollback before cutover.
Keep the Pacific pause, old claims, and original routing in place until those requirements
pass. Successful natural sorter and sync runs remain part of the parent placement task.

Private inventories, frozen scope, logs, CSI events, and immutable slice baselines are in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-05-west-file-prep-20261006T042911Z/`.

## October 5 authenticated WebDAV qualification

A fresh read-only Job tested the West candidate through rclone WebDAV on Haosu. The server and
client ran as UID/GID 1000 with no added capabilities or API token. Each container used 1 CPU
and 2 GiB with equal requests and limits. Both images were pinned to the digests used by
earlier qualification Jobs. The server bound only to `127.0.0.1:8080` inside the Pod. The Job
used the existing WebDAV Secret and created no Service or Ingress.

Missing and invalid credentials each returned HTTP 401. An authenticated `PROPFIND` returned
HTTP 207 and listed `IHV`, `IHV_UPLOAD`, and `_cvat`. A complete CVAT PNG returned HTTP 200
with 3,221,973 bytes. Its SHA-256 was
`1c156657ce4d0cf2b0c544cadb7b3f42110f00e823d8253996efecb126bb21be`. A ranged intake read
returned HTTP 206 with 65,536 bytes and matching range metadata. Its SHA-256 was
`ada06e5fb2c8a525287023a8da23e2a03862b700c49be7e0183fbb56c3d1446d`. Both reads matched fresh
independent S3 downloads. The intake check covers only the first 64 KiB of
`IHV_UPLOAD/ihv_reports/Iron Horse.zip`.

Job `ihv-west-webdav-read-20261005` completed at `2026-10-06T05:50:07Z`. The client exited zero
after all assertions passed. Kubernetes then stopped the native WebDAV sidecar with SIGTERM,
recorded as exit 143. The server log confirms signal handling and shutdown after the client
finished. The initial archive check incorrectly required sidecar exit zero. The corrected check
verifies client success, completion order, and the server shutdown log. The Job, Pod, logs, and
CSI events were archived before normal guarded Job deletion. All 48 claim identities, paused
controller specs, and Service and Ingress specs remain unchanged.

This check qualifies authenticated reads through the candidate's application permissions. That
read-only check did not verify write behavior, canonical HTTPS routing, or the field-machine
mount. Intake and sorted staging remain active and have not reached their downloaded-content
checks. Keep full source reconciliation, consumer cutover, and natural sorter and sync proof
open. The private Job definition, source hashes, completion proof, and immutable baseline are
in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-05-west-webdav-20261006T054856Z/`.

## October 5 isolated WebDAV write qualification

A fresh Haosu Job tested WebDAV writes on the West candidate in one unique test directory. The
pinned rclone image has no configured user, so its default server user is UID 0. The test used
UID/GID 0 with all capabilities dropped and no API token. The HTTP client ran as UID/GID 1000
and used the existing WebDAV Secret. Both containers used 1 CPU and 2 GiB with equal requests
and limits. The server bound only to localhost and created no Service or Ingress.

Missing and invalid credentials each failed `MKCOL` with HTTP 401. An authenticated request
confirmed the unique directory did not exist before creation. An unauthenticated `PUT` returned
HTTP 401 and created no file. Authenticated directory creation, upload, read, rename, listing,
and deletion all passed. The test checked exact 1 MiB content after upload and rename. It also
checked that renamed and deleted source paths returned HTTP 404. The server retained one final
test file for a separate fresh-mount check. All test writes stayed outside the staging prefixes
and existing media paths.

A fresh read-only Job on Fullerton read that file as UID 1000. It matched all 1,048,576 bytes
and SHA-256 `fbbab289f7f94b25736c58be46a994c441fd02552cc6022352e3d86d2fab7c83`. The file had
UID/GID 0 and mode `0644` inside a UID 0 directory with mode `0755`. No ownership or mode
change was needed for this readback. This check proves cross-node visibility after normal
writes, without testing a power-loss recovery.

The writer and reader Jobs completed at `2026-10-06T06:01:11Z` and `2026-10-06T06:01:48Z`. Both
check containers exited zero. Kubernetes stopped the native WebDAV sidecar with SIGTERM after
the client finished. A cleanup Job first required the exact file name, size, hash, and
directory contents. It then removed only the test file and its unique directory, completing at
`2026-10-06T06:02:01Z`. All three successful Jobs, Pod logs, and CSI events were archived
before normal guarded Job deletion. All 48 PVC identities and specs remain unchanged.
Deployment, CronJob, Service, and Ingress identities and specs also match their baselines.

This check qualifies isolated WebDAV writes and fresh readback on the candidate. It does not
qualify writes to arbitrary copied media, canonical HTTPS routing, or the field-machine mount.
Intake and sorted staging remain active. Keep full content checks, final source reconciliation,
consumer cutover, and natural sorter and sync proof open. Private definitions, image
configuration, hashes, logs, CSI events, and the immutable baseline are in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-05-west-webdav-write-20261006T055920Z/`.

## October 6 candidate health and resume preflight

A fresh read-only Job ran the deployed filesystem-health command against the West candidate on
Fullerton. It preserved the deployed child script, failure-log wrapper, and both image digests.
The probe changed the claim, identity, placement, resource floor, and main-container user. The
main container ran as UID/GID 1000 with all capabilities dropped. Both containers requested and
limited 1 CPU and 2 GiB. The candidate mount was read-only and the Pod had no API token. Alert
delivery was disabled, and the probe omitted email and Slack Secret references. The probe had a
distinct label and no CronJob owner. It cannot satisfy the paused production health schedule's
success requirement.

Job `ihv-west-candidate-space-health-20261006` completed at `2026-10-06T08:15:23Z`, or 01:15
Pacific. The runtime initializer and health container both exited zero. The deployed health
script reported a 10.00 TiB quota with 3.23 TiB used. It reported 7,442.75 GB available, above
its unchanged 500 GB threshold. These are rounded `statvfs` observations during staging. They
do not establish physical pool capacity, complete copied bytes, or a final cutover check. The
child script retains its original hardcoded claim label in the output. The archived Job
definition identifies the candidate as the actual mount.

A separate fresh Job qualified the maintained health template on the same West candidate. The
deployed path uses runtime digest `7d8c2862` and the `scripts.run_with_python_failure_logging`
wrapper. The maintained path uses runtime digest `97e52aa3` and
`k8s.run_with_python_failure_logging`. The private definitions retain both full image digests
and bootstrap commands. Job `ihv-west-candidate-space-maintained-20261006` completed at
`2026-10-06T08:22:03Z` with both containers exiting zero. It reported 3.33 TiB used and
7,332.06 GB available, above the same 500 GB threshold. Staging continued between the two quota
observations. Align the production health template with the qualified maintained path during
cutover. This successful-path test does not qualify failure-alert delivery, which was disabled
for both probes.

The current resume preflight is:

| Workload | Schedule    | Explicit time zone    | Concurrency | Missed-execution deadline | Runtime deadline |
| -------- | ----------- | --------------------- | ----------- | ------------------------- | ---------------- |
| Health   | `0 * * * *` | unset                 | `Forbid`    | unset                     | 300 seconds      |
| Sync     | `0 2 * * *` | unset                 | `Forbid`    | unset                     | 86,400 seconds   |
| Sorter   | `0 1 * * *` | `America/Los_Angeles` | `Forbid`    | unset                     | 36,000 seconds   |

All three CronJobs remain suspended and have no active Job references. The sync Lease is
absent. No current Pod object mounts the original shared claim. Neither observation establishes
old-process fencing on unreachable nodes. Before resuming, verify writer termination and select
explicit protection against missed executions. Keep existing schedule semantics and `Forbid`
concurrency when preparing guarded resume patches. No resume patch was applied in this
checkpoint.

Both Job definitions, completions, logs, and CSI events were archived before normal guarded Job
deletion. All 48 PVC identities and specs remain unchanged. Deployment, CronJob, Service,
Ingress, and Lease identities and specs also match their baselines. The three paused file
CronJobs retain their previous status and success timestamps. Intake and sorted staging remain
in the copy phase. Keep full content checks, final source reconciliation, cutover, and natural
sorter and sync proof open. Private baseline, probe, preflight, and cleanup evidence is in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-06-west-health-20261006T081244Z/`.

## October 6 bounded start deadlines

The maintained sync and sorter CronJobs now allow starts up to 3,600 seconds late. The hourly
filesystem-health CronJob allows starts up to 300 seconds late. These limits follow existing
repository patterns and skip older missed executions. A missed execution within its limit can
still start after resumption. The start deadlines do not change runtime deadlines or replace
writer termination, source reconciliation, and consumer acceptance. See the
[Kubernetes deadline and suspension rules](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/#deadline-for-delayed-job-start).

Server dry-runs validated deadline-only JSON patches. Each patch tested the CronJob UID,
resource version, suspended state, and `Forbid` policy before adding the deadline. All three
live patches preserve suspension, schedules, time zones, runtime deadlines, images, and claims.
Their complete specs differ only by the added start deadline. Their status and success
timestamps remain unchanged. All 48 PVC identities and specs match the baseline. Deployment,
Service, Ingress, Lease, and unrelated CronJob identities and specs also match.

Focused manifest, renderer, node-registry, and failure-logging tests pass. The repository gate
passes lint, build, and tests. Independent Standards and Intent reviews report no findings.
Bulk staging remains active. Keep full content checks, final source reconciliation, writer
termination, cutover, and successful natural sorter and sync runs open. Private baseline,
server validation, guarded patches, and readback evidence is in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-06-west-cron-deadlines-20261006T084014Z`.

## October 6 source-writer preflight

Intake copying finished at `2026-10-06T12:26:15Z`, or 05:26 Pacific. Sorted copying finished at
`2026-10-06T12:50:50Z`, or 05:50 Pacific. Both prefixes are now in downloaded-content checks.
The staging Job remains active. The 217-file CVAT check has already passed. These phase changes
establish copy progress. They do not establish complete content verification or a frozen
source.

Fresh inspection at 07:34 Pacific found the Studio nightly uploader idle with last exit zero.
Its saved state reports successful completion at `2026-10-06T09:13:00Z`, or 02:13 Pacific. Its
effective bucket is `ihv-cenic`, with intake prefix `IHV_UPLOAD` and sorted prefix
`IHV/SORTED`. All three installed upload and local-bisync wrappers match repository SHA-256
values. The loaded nightly agent can run again at 02:00. The running bisync wrapper operates
between local disks. Studio's S3 and CephFS mount agents are unloaded. No agent setting
changed.

Dagster reports no queued, starting, started, or canceling runs at the checkpoint. Its shared
media-operation ticket list is empty. The daemon and webserver each still request one replica.
The direct-ODM schedule is `RUNNING`. Both media sensors use a running default in the inspected
code. Their persisted `DECLARED_IN_CODE` state does not establish a pause. Future runs can
write compute logs and reports under `IHV_UPLOAD/_dagster_artifacts/`.

| Writer or consumer           | Verified scope                                                 | Required final control                                                             |
| ---------------------------- | -------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| Studio nightly uploader      | Intake and sorted S3 trees                                     | Hold the nightly agent and verify its child writers stopped                        |
| Dagster daemon and webserver | Intake artifacts and operations that can change sorted objects | Stop both launch paths and verify run and step writers stopped                     |
| Cluster sorter               | Sorted S3 and the original shared claim                        | Preserve suspension and verify old-process termination                             |
| Cluster sync                 | Reads intake S3 and writes the original shared claim           | Preserve suspension and check its Lease before admitting another writer            |
| CVAT file consumers          | Exact private references plus backend files                    | Preserve zero replicas and refresh database references before acceptance           |
| Semantic launcher            | Private `_cvat/` outputs                                       | Hold launches that can affect referenced keys and verify their Job writers stopped |

The field-capture API reports upload prefix `IHV/SCOUT`. The inspected semantic launcher writes
new outputs below `_cvat/semantic/selfservice`. Those outputs do not establish changes to the
217 frozen private references. Refresh exact CVAT references before final acceptance. Regional
artifact-copy jobs read West and write their separate destinations. Keep their independent
placement and schedules. No active Dagster run or step Job was found. An East artifact-copy Job
remains active and is outside the shared-file pause.

Server dry-runs validated stop patches for both Dagster Deployments. Each patch tested UID,
resource version, current replica count, and `Recreate` strategy. Only the dry-run replica
count changed to zero. Live replica counts remain one. No stop patch was applied. These patches
are preflight evidence. Fresh guards are required before later application.

All 48 PVC identities and specs remain unchanged. All Deployment, CronJob, and StatefulSet
identities and specs match the baseline. The three file CronJobs remain suspended with their
bounded start deadlines. No current Pod object mounts the original shared claim, and its sync
Lease is absent. These observations do not fence processes on unreachable nodes or manual S3
writers. No source writer was stopped and no ticket was acquired or released in this
checkpoint.

The next gate remains successful downloaded-content checks for intake and sorted media. After
that gate, stop the relevant writers through their verified controls. Confirm writer
termination before final inventories and reconciliation. A migration ticket, when used, is
itself an intake object. Its creation and removal require reconciliation within the exact
inventory scope. Preserve the local bisync process, unrelated APIs, regional replicas, old
claims, and file pause. Keep backend recovery, application cutover, and natural sorter and sync
acceptance open.

Private sanitized activity, prefix, wrapper-hash, dry-run, and unchanged-state evidence is in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-06-west-writer-preflight-20261006T143259Z`.

## October 6 isolated S3 write-fence qualification

A temporary bucket verified a tenant-owned S3 write fence through both West endpoints. The
probe used the existing S3 credentials and verified the same bucket owner as `ihv-cenic`.
Production versioning is enabled, so the temporary bucket also enabled versioning. No
production policy, object, or versioning setting changed. Ceph documents standard S3 management
for [bucket policies](https://docs.ceph.com/en/latest/radosgw/bucketpolicy/).

The test policy denied `s3:PutObject*` and `s3:DeleteObject*` for two media prefixes and one
exact private key. Its `Principal: "*"` selector applied to the tested tenant requests. The
final probe completed 53 recorded operations with 21 expected denials. Each denied SDK request
returned HTTP 403 with `AccessDenied`. Protected overwrites, new objects, current and version
removal, server-side copy, tag changes, and ACL changes were blocked. New multipart uploads,
additional parts, and completion of an upload started before the fence were also blocked.
Authenticated reads still returned exact bytes through the cluster and public West endpoints.
An unrelated write succeeded during the fence. Normal protected writes succeeded after removal.

The same valid public-endpoint signed PUT returned HTTP 200 before the fence, HTTP 403 with
`AccessDenied` during it, and HTTP 200 after removal. The signature and request stayed the
same. This verifies policy enforcement on a request signed before the fence. No credential
values or signed URLs were retained in the evidence.

Cleanup verified owner identity, the exact test policy, allowed object keys, probe metadata,
and content hashes. It removed only test-owned versions and the incomplete multipart upload,
then confirmed bucket absence. The final probe removed eight verified versions. Both earlier
probe buckets were also removed. All three temporary buckets are absent.

The production policy retains its two statements and SHA-256
`2757f18f04eb3751179a90a201add7fa4c1301b5166e6b8c2942fe70b9d994d7`. Production ownership and
versioning match the baseline. All 36 Deployment, 31 CronJob, six StatefulSet, and 48 PVC
identities and specs remain unchanged. File schedules stay suspended. Intake and sorted content
checks remain active. No production fence was applied and no source writer was stopped.

This qualification covers the tested S3 operations and endpoints. It does not establish old
filesystem-process shutdown or a quiescent production source. Before a production fence,
complete staging checks and stop relevant writers through their normal controls. Refresh the
production policy, ownership, and exact source scope. Preserve existing policy statements and
verify reads and denied writes after the change. Reconcile migration-ticket objects within the
intake inventory. Keep final source reconciliation, application cutover, and natural sorter and
sync acceptance open.

Private probe code, results, baseline hashes, cleanup, and unchanged-state evidence is in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-06-west-s3-fence-20261006T162238Z`.

### Exact production scope qualification

A second qualification used all 217 exact CVAT keys from the immutable staging scope. The
production fence candidate preserves both existing policy statements and adds one deny
statement. Its 219 resources cover `IHV_UPLOAD/*`, `IHV/SORTED/*`, and the 217 private keys.
The candidate is 25,219 bytes, with SHA-256
`a7a52563b62d1ecbb0bfb89ae1e008e90383c061c52d9a6b224a5c9a12dc9548`. It was not applied.

[Amazon S3 documents a 20 KB policy limit](https://docs.aws.amazon.com/AmazonS3/latest/userguide/add-bucket-policy.html).
The deployed West service accepted the larger policy in an isolated bucket. The test retained
both existing statements with test-bucket resource names. Its longer bucket name increased
policy size to 31,232 bytes. This live result qualifies the tested West service, not Amazon S3
or an untested policy size.

The probe completed 273 recorded operations with 238 expected denials. All 217 exact private
keys rejected writes with HTTP 403 and `AccessDenied`. An unreferenced neighboring private key
remained writable and readable. The earlier read, signed-request, version, metadata, and
multipart checks also passed. Cleanup removed nine verified versions and one incomplete
multipart upload, then confirmed bucket absence. No production objects or policy changed.
Production owner, versioning, workload specs, and claim identities match the earlier
checkpoint.

Both downloaded-content checkers remain active. Their read counters increased by 5.47 GB and
15.69 GB during a 30.45-second sample. These counters prove process activity, not matched
content or a completion percentage. No source writer stopped, and file CronJobs remain paused.

Complete the content checks before stopping source writers. Refresh policy identity and the
exact CVAT references before a production fence. Rebuild the candidate if either source
changes. Verify live reads and denied writes before final inventories and reconciliation. Keep
consumer cutover and natural sorter and sync acceptance open.

Private candidate, scope identity, probe results, cleanup, checker activity, and
unchanged-state evidence is in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-06-west-fence-scope-20261006T170514Z`.

## October 6 staging failure and additive reconciliation

The initial staging Job failed at `2026-10-06T20:20:05Z`. The 217-file CVAT check passed.
Sorted media passed downloaded-content checks for all 243,126 files with zero differences.
Intake matched 633,310 files but reported 94 missing Dagster artifacts. No other content error
appeared in the retained log. Preserve this failed Job as failure evidence.

A fresh read-only Job reproduced all 94 missing files as UID 1000. These paths were absent from
the original inventory. Their current source objects total 69,305 bytes. Their source creation
times follow the copy start. Source creation occurred during copying for 92 objects and after
completion for two objects. This evidence identifies source growth during staging. It does not
indicate a node failure.

The refreshed intake inventory contains 633,504 objects. It reports 196 additions, totaling
144,526 bytes, with no changed or removed objects. All additions are Dagster artifacts. All
243,126 sorted identities still match. These listings ran with source writers active. They are
checkpoint inventories, not final inventories from a frozen source.

The [reconciliation Job](../../../storage/k8s/west-shared-media-reconcile.job.yaml) copies only
those 196 exact paths. Its immutable ConfigMap contains the file list and source inventory
hash. The command checks the list hash, count, and paths before copying. It uses `--immutable`
and performs no deletions. Its West placement retains the existing Hartford exclusion from the
registry. The initial 94-file repair and the maintained repair both passed. A fresh UID 1000
read also matched those 94 files. The full delta repair passed all 196 downloaded-content
checks with zero differences. It completed at `2026-10-06T21:00:23Z`. A fresh read-only
Fullerton Job also matched all 196 files as UID 1000. That Job completed at
`2026-10-06T21:01:34Z`.

The original failed Job remains failed. Delta verification does not establish source quiescence
or completed consumer cutover. Deployment, CronJob, StatefulSet, and claim identities and specs
match the slice baseline. Source writers, production routing, and file pauses remain unchanged.

Studio access failed at this earlier checkpoint because UniFi Teleport was inactive. The later
cutover record confirms working SSH through the saved VPN connection. That record supersedes
the access blocker. Backend recovery and full application acceptance remain open.

Private inventories, missing-file reproduction, repair Jobs, logs, CSI events, and unchanged
control evidence are in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-06-west-file-migration-20261006T205030Z/`.

## October 6 shared-media cutover through UniFi

Studio SSH works through the saved Dream Wall connection in WiFiman Teleport. Its address is
`192.168.1.200`, with SSH bound to `192.168.2.6`. The earlier access failure came from an
inactive VPN. A new Studio address was not required.

The Studio nightly uploader was idle before its hold. A scheduled Dagster run completed
successfully before both launch paths stopped. Their Pods terminated, and no active run or
shared-media ticket remained. Local bisync settings stayed unchanged.

The production S3 fence preserved both existing policy statements. It blocked both media
prefixes and all 217 current CVAT references. Production checks recorded 219 HTTP 403 denials
and usable authenticated reads. Frozen listings found 68 later intake additions, totaling
50,138 bytes. No intake object changed or disappeared. All 243,126 sorted identities still
match. All 217 CVAT references and source identities also match.

The final additive repair passed downloaded-content checks for all 68 files. A separate
read-only UID 1000 Job matched those files. Another fresh UID 1000 Job matched all 217 private
files. The earlier bulk checks and both additive repairs cover the frozen source scope. The
original staging failure remains retained. The candidate reports 2,865,443,635,200 bytes
available, above the existing 500 GB threshold. Root directory modes remain `0755`.

Guarded patches moved all 14 paused consumer specifications to `ihv-data-cephfs-west-v1`.
WebDAV now serves that claim through its existing HTTPS route. Authentication checks reject
missing and invalid credentials. Exact source-file reads and isolated writes pass. Studio also
reads the written bytes through HTTPS over UniFi. A fresh reader on another West node checks
the production write as UID 1000. Cleanup removes only the isolated test directory. Capacity
alerts now select the West claim. Prometheus exposes capacity samples for that claim. Both
loaded alert rules have healthy evaluations.

The recurring mirror now refreshes canonical sorted media with additive copy after intake sync.
Both operations share the existing Lease and exit-status trap. A focused failure test verifies
that sorted-copy failure reaches the release sidecar and cannot report success. The original S3
policy, Studio nightly schedule, and Dagster replica counts are restored. The sync and health
schedules are active. The sorter retains its West claim but remains suspended. Its old winddown
record lacks runtime termination proof for the former unavailable node. Current Pod and event
absence do not establish termination.

The historical temporary archive is absent. No sorter Job started during the brief resume. Get
runtime termination evidence before admitting another sorter. Then verify its natural run.

Keep CVAT file consumers paused until backend recovery and application acceptance pass. Refresh
their exact private references again before application acceptance. The later notebook update
and natural mirror acceptance are recorded below. Verify a successful natural sorter run before
closing the migration and placement items. Preserve all old claims and independent regional
backups.

Private source controls, frozen inventories, guarded patches, Jobs, HTTPS checks, and
validation evidence are in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-06-west-file-cutover-20261007T022741Z/`.

## October 6 notebook shared-media defaults and natural mirror acceptance

The natural CronJob-owned mirror completed at `2026-10-07T03:42:20Z`. Intake sync finished
before canonical sorted-media copy. Both main containers exited zero, and the release sidecar
deleted the Lease. The Job mounted the West shared-media claim on a West node. The natural
04:00 UTC capacity Job also completed on West. It reported about 2.86 TB available, above the
existing 500 GB threshold. These runs establish recovery and scheduled operation.

The maintained Hub values and both image probe manifests now use the West shared-media claim.
Volume names, read-only mount paths, notebook home storage, images, resources, and credentials
remain unchanged. The live Hub upgrade reuses its current values with three claim changes. Its
server dry run changes only the Hub Secret values and the Hub restart checksum.

Keep YOLO and SAM3 full-profile acceptance open until backend recovery permits fresh startup.
Keep the sorter suspended until its old runtime termination is verified. Then verify its
natural run. Preserve all old claims and independent regional backups.

The upgrade deployed Hub revision 33, which now reports Ready. All 19 generated profile Pod
specifications use the West shared-media claim read-only. Hub and proxy specifications match
the baseline apart from the Hub Secret checksum. Authentication and extra-file hashes match the
baseline. No user server ran during the upgrade.

A fresh Sensor Data image Job starts on West as UID 1000. Its mount reports `ro,relatime`. Both
complete files match fresh authenticated S3 reads by size and SHA-256. Attempts to open those
files for writing fail.

The first reader failed an incorrect errno assertion after its first content check. Its
evidence remains retained. The corrected reader completes with zero writes. This proof covers
notebook shared-media access. Full YOLO/SAM3 startup still requires backend recovery.

The YOLO and SAM3 volume overrides also omit the dynamic home mount. That existing persistence
gap has a separate priority task.

Private Job logs, source hashes, Helm checks, and generated profile specifications are in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-06-west-notebook-migration-20261007T041204Z/`.

## October 6 notebook home storage repair

The live Hub generator reproduced the missing YOLO home mount. Both profile volume lists
replaced the chart's inherited home and shared-media settings. Dictionary overrides now merge
only the CVAT and optional SAM3 token mounts. The chart supplies the dynamic home and West
shared-media mounts through their existing settings.

The candidate passes the deployed KubeSpawner generator for all 19 profiles. YOLO and SAM3 each
gain exactly one writable home claim at `/home/jovyan`. Their original shared mounts, images,
resources, placement, and credentials match the baseline. The other 17 profile specifications
match exactly. All 20 focused profile tests pass.

The Helm server dry run changes four profile storage settings. It changes only the Hub values
Secret and the Deployment restart checksum among 14 rendered objects. Authentication data and
extra files match the baseline. Full authenticated YOLO/SAM3 startup and restart persistence
remain open until CVAT backend recovery permits those profiles.

The sorter remains suspended. Its former Pod and logs are absent. Tenant authorization rejects
node-runtime proxy access. Neither absence nor authorization failure proves that the former
process stopped. Verify runtime termination before resuming the sorter. Then retain a
successful natural CronJob run. CVAT backend workers remain at zero replicas, and their file
claim remains on Pacific storage.

A fresh read-only backend probe on `rci-nrp-gpu-05.sdsu.edu` reached its 180-second deadline at
`2026-10-07T05:18:45Z`. Volume attachment succeeded. CSI mount events report a timeout and an
existing operation for the Pacific volume. Retained evidence shows no container startup or
completed source read. The failed Job and captured Pod and CSI evidence remain retained. This
attempt does not identify the storage failure's cause or qualify a complete backend source.

A separate CVAT TLS-health Job reports `DeadlineExceeded` despite its successful Pod exit. The
Pod started at `2026-10-07T04:02:26Z` and exited zero five seconds later. The Job received its
failure condition at `2026-10-07T04:05:58Z`. Its log contains a successful certificate check.
Later scheduled Jobs pass. These results establish recovery, not the failure's cause. The
Maintenance Tasks list retains a separate investigation. Preserve the failed Job.

Full repository validation remains open. The command `direnv exec . make lint build test`
finished its first format check. The run stopped during lint after the host load average
reached about 468. Build and aggregate tests did not run. Rerun the same command when host
contention clears.

Private baselines, generated profile specifications, guarded Helm results, and failure evidence
are in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-06-west-migration-task-20261007T050240Z/`.

## October 6 sorter resume and paired backend check

The former sorter Pod was assigned to `cph-dgx-node9.humboldt.edu`. A fresh Prometheus sample
reports `node_boot_time_seconds` as `1791223994`, or `2026-10-05T18:13:14Z`. The node reports
Ready with fresh heartbeats and boot ID `3c941547-c971-4a53-a48c-e87481e9a003`. This reboot
occurred after the old Job's October 2 deadline and October 4 deletion request. It establishes
that the original process ended. Earlier Pod absence alone did not establish termination.

Job `ihv-west-sorter-preflight-20261007` passed on Haosu at `2026-10-07T06:48:54Z`. It used the
deployed sorter image, resources, West claim, and database Secret references. Its changed
command performed only source reads and a local boundary export. The read-only intake directory
had six immediate entries. PostGIS exported all 39 boundaries into a 41,230-byte KML file. Both
containers exited zero. This preflight did not run sorting or publish reports.

The guarded resume changed only `spec.suspend` from true to false. The server dry run and live
readback match that exact change. No prior sorter Pod or active sorter Job remained. The sync
Lease was absent. The CronJob retains `Forbid`, its one-hour start deadline, West media claim,
images, and resources. Its schedule remains 01:00 in `America/Los_Angeles`. The natural run's
completion and report readback are recorded below. CVAT and notebook acceptance remain open.

Paired read-only Jobs used the same UID 1000 command, pinned image, resources, and node,
`exp-19-10.sdsc.optiputer.net`. Only their claim and diagnostic identities differed. The West
control completed at `2026-10-07T06:49:28Z`. The Pacific backend probe could attach its volume,
but CSI mount events reported a timeout and an existing operation for that volume. It did not
start its container. Its Job failed at the 180-second deadline, `2026-10-07T06:52:23Z`. The
failed Job and its captured Pod and CSI evidence remain retained. Both successful diagnostic
Jobs were archived and removed with UID and version guards. This comparison isolates a Pacific
claim mount blocker in this check. It does not identify the underlying storage cause or prove
complete backend source readability.

Keep CVAT backend consumers paused and preserve `cvat-backend-data`. Obtain a complete readable
source or verified backup before copying its writable data, keys, and logs to West. Then verify
CVAT application work and authenticated YOLO/SAM3 startup and restart persistence. The West
control's directory read does not replace the earlier downloaded-content checks.

Scoped S3 discovery under `_cvat/backups/` found one 6,277,728-byte annotation backup for
task 15. That annotation export does not qualify a complete backend source with writable files,
keys, and logs. The current tenant identity cannot list VolumeSnapshots. Other backup scopes
remain unverified.

Private baselines, boot evidence, guarded patches, Job definitions, logs, and CSI events are
in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-06-west-task-20261007T064559Z/`.

## October 7 natural sorter acceptance

Job `ihv-sort-unsorted-nightly-29856000` completed at `2026-10-07T08:06:26Z` on
`node-2-7.sdsc.optiputer.net` in West. Its CronJob owner UID and scheduled timestamp match the
original 01:00 Pacific schedule. The Pod mounted `ihv-data-cephfs-west-v1`. Both containers
exited zero. Job, Pod, logs, and CSI events remain archived in the private evidence directory.

Authenticated S3 downloads verified all three fresh reports by complete byte count and SHA-256.
The structured report contains 84,439 inventory entries: 83,984 files and 455 directories. Its
processing summary handles all 91 sets, with no reused sets or set errors. The progress report
declares `completed` with 91 of 91 sets processed. These results establish successful natural
sorting and report publication. CVAT and full notebook acceptance remain open until backend
recovery.

## October 7 validation timeout and recheck

The command `direnv exec . make lint build test` passed lint, all three Mypy groups, frontend
typecheck/build, JavaScript tests, and shell tests. The Python suite then stopped at
`test_negative_contracts[odm_protocol_writes-read-only]`. Its Mypy subprocess exceeded the
existing 120-second deadline. Pytest reported one failure, 2,950 passes, and 30 skips. The
remaining Python tests and all Dagster tests did not run.

The unchanged focused test passed in 26.87 seconds. Total command time was 34.16 seconds, with
3.83 seconds of user CPU time and 3.21 seconds of system CPU time. Host contention, cache
state, and fixture behavior remain candidate causes. This retry establishes recovery only. A
separate Maintenance task retains the timing investigation. No timeout, typing assertion, or
source code changed. The unchanged full gate now passes lint, build, JavaScript tests, and
shell tests. It also passes 4,522 main Python tests and 148 Dagster tests, with 38 main-suite
skips. The successful rerun establishes recovery and complete current validation. The separate
Maintenance task retains cause investigation.

```bash
direnv exec . .venv/bin/python -m pytest -W error \
  'tests/test_negative_type_contracts.py::test_negative_contracts[odm_protocol_writes-read-only]'
direnv exec . make lint build test
```

The private evidence directory above retains both gate logs, focused-test timing, and exact
remaining acceptance requirements.

## October 7 backend source qualification

A fresh Pacific-local read did not qualify the backend source. Normal Pacific scheduling placed
`ihv-local-pacific-read-20261007` on `fiona.its.hawaii.edu`. The claim attached, but CSI
reported a mount timeout and an existing operation for its volume. No reader startup was
observed. The Job reached its 180-second deadline at `2026-10-07T08:34:56Z` and reported Failed
at `2026-10-07T08:34:58Z`.

The West control, `ihv-local-west-control-20261007`, completed on the same Hawaii node at
`2026-10-07T08:32:49Z`. Both probes used the same pinned BusyBox image, UID 1000, read-only
command, and 1 CPU/2 GiB requests and limits. The control read all four West root entries and
exited zero. This result verifies that the node and image can read the West claim. Pacific
placement did not remove the backend mount blocker in this check. The underlying storage cause
remains unproven. A root-directory read does not establish full copied-content acceptance.

Earlier probes pinned to Guam could not schedule because the node lacked a free CPU. Both
reached their deadlines without node assignment. They provide scheduling evidence only. The
later Pacific probe kept the resource requests and used normal regional scheduling. Failed Jobs
remain retained. The successful West control's definition, Pod, logs, and events are archived.
Normal deletion used its UID and resource-version guards.

Complete authenticated S3 listings inspected these scopes on the public West endpoint:

| Bucket         | Scope                                                            | Finding                                                                           |
| -------------- | ---------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| `ihv-cenic`    | Root, `_cvat/`, and `_cvat/backups/`                             | One task annotation export under the backup prefix                                |
| `ihv-cenic`    | `_backups/`                                                      | ChirpStack and alert-audit prefixes                                               |
| `ihv-cenic`    | `IHV/BACKUPS/`                                                   | Direct ODM state prefix                                                           |
| `ihv-cenic`    | `backup/`, `backups/`, `cvat/`, and `IHV_UPLOAD` backup prefixes | No entries                                                                        |
| `ihv-cenic-s3` | Root, `_cvat/`, and `_backups/`                                  | Media prefixes at root, with no entries in either inspected CVAT or backup prefix |

The complete recursive `_cvat/backups/` listing contains only
`task15-yolo-trial-20260927/annotations.json.gz`, at 6,277,728 bytes. It does not contain the
complete backend data, keys, and logs. These scoped findings do not prove that no backup exists
in another region, prefix, local directory, or external system. Other sources remain
unverified.

The live Deployment and CronJob inventory found seven Deployments that mount the backend claim.
All seven have zero replicas. No inspected CronJob mounts that claim. This inventory does not
cover other workload kinds or external backup systems. All 48 claim identities and
specifications, 19 relevant Deployment specifications, and five relevant CronJob specifications
match the slice baseline. Production configuration remains unchanged.

Keep CVAT paused and preserve its backend claim. Obtain a complete readable source or verified
backup before copying to West. Then verify application work and authenticated YOLO/SAM3 startup
and restart persistence. No claim cutover or notebook acceptance is complete in this slice.

Private source listings, probe definitions, Pod observations, CSI events, preservation checks,
and immutable baselines are in:

`/Users/josephording/Downloads/ihv-health-evidence/2026-10-07-cvat-source-20261007T082623Z`.

## Source reconciliation gate

The [inventory comparison tool](../../../storage/recovery/compare_s3_inventories.py) compares
complete size/ETag/key CSV files from the existing inventory command. It records input SHA-256
values and every added, removed, or changed key. It rejects duplicate keys, missing identities,
incomplete `.tmp` files, and objects outside the selected prefix. Exit zero means the source
metadata matches. Exit one means source drift. Exit two means invalid input. Matching metadata
does not prove destination content, writer shutdown, or a frozen source.

Use the same bucket, endpoint, and exact prefix for both listings. Keep source credentials in
the existing environment. Require staging completion and downloaded-content checks before final
acceptance. Stop relevant source writers through their normal controls before the final
listings. Preserve their original settings for rollback.

```bash
MIGRATION_EVIDENCE=/private/path/to/migration-evidence
python storage/recovery/inventory_live_s3_objects.py \
  --bucket ihv-cenic --endpoint-url https://s3-west.nrp-nautilus.io \
  --prefix IHV_UPLOAD/ --output "$MIGRATION_EVIDENCE/intake-final.csv"
python storage/recovery/compare_s3_inventories.py \
  --before "$MIGRATION_EVIDENCE/intake-current.csv" \
  --after "$MIGRATION_EVIDENCE/intake-final.csv" \
  --prefix IHV_UPLOAD/ --output "$MIGRATION_EVIDENCE/intake-reconciliation.json"
```

Repeat those commands for `IHV/SORTED/` with the sorted inventory paths. Inspect the report and
command exit status. Reconcile every reported change before accepting the candidate. Refresh
CVAT database references and authenticated metadata for their exact private objects. Keep the
full downloaded-content checks and consumer permission checks as separate requirements.

The paused WebDAV, sorter, sync, and health controllers depend only on the shared-media claim.
Seven CVAT Deployments also require the separate backend claim. The consensus, quality-report,
and webhook workers have only the shared-media mount. Their claim list alone does not establish
usable CVAT dependencies. Keep all CVAT controllers paused until backend-file recovery and
application acceptance pass.

A fresh October 5 checkpoint found six added intake objects, totaling 4,424 bytes. All six are
Dagster compute-log objects. The comparison returned exit one. It found no changed or removed
intake objects. All 243,126 sorted-object identities matched, with exit zero. Both complete
listings and comparison reports are retained in private evidence. These listings ran while
source writers remained active. They are not final cutover inventories. Reconcile the additions
and any later changes after staging completes.

Private checkpoint evidence is in
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-05-west-reconcile-20261006T045952Z/`.

## Required migration sequence

1. Qualify West destination provisioning, capacity, and fresh file reads and writes with
   tenant-owned probes.
2. Inventory required source data and obtain complete copies with retained identities and
   content hashes.
3. Quiesce file writers for final reconciliation and preserve application queues and database
   references.
4. Verify exact file bytes, ownership, permissions, keys, and a rollback copy before switching
   consumers.
5. Change maintained Helm and workload manifests to the verified West claims, then verify
   application behavior.
6. Enable independent regional copies and verify primary writes and fresh startup during a
   mirror outage.

CVAT acceptance includes annotation, import, export, quality, consensus, and webhook work.
Shared-media acceptance includes WebDAV reads, successful sorting and sync, and fresh health
checks. Remove media mounts from workers that do not need source files. Required media
consumers must use the verified West primary. Mirror failures must not gate application
startup.

Keep deployment defaults and live state aligned after the cutover. Preserve old claims and
unrelated regional database replicas. Retire redundant objects only after their data and
recovery role are verified. No administrator privilege, CSI repair, or native Ceph mirroring is
a required migration step.

## October 7 backend recovery and West cutover

A new paired check on `fiona.its.hawaii.edu` reads both the Pacific backend and the West
control. The source inventory runs as UID 1000 through a read-only mount. It reads and hashes
all 25 files, totaling 23,660,442 bytes, and records 92 directories. It finds no symlinks. The
inventory includes writable data, keys, logs, and temporary-storage directories. The source
manifest stays identical before and after the copy while backend consumers are paused. This
successful read is recovery evidence. The earlier Pacific CSI failure's cause remains
unresolved.

The maintained [backend claim](../../../storage/k8s/cvat-backend-data-west-pvc.yaml) creates
`cvat-backend-data-west-v1` on `rook-cephfs`. The copy preserves file bytes, UID, GID, modes,
and modification times. A separate UID 1000 reader on `rci-nrp-gpu-05.sdsu.edu` verifies the
complete manifest from a fresh read-only West mount. An attempted marker write returns `EROFS`.
The original Pacific claim and every pre-existing claim retain their UIDs and specifications.

An encrypted snapshot contains the backend tree and inventory manifest. A single temporary
ciphertext is uploaded independently to versioned West, East, and Central object storage. All
three full downloads match SHA-256
`d90a4cbbf24023657515839506c2cb6a44904f78b3cdba3da3549026c5401614` and length 1,825,135 bytes.
Anonymous requests return HTTP 403. The object key is
`_backups/cvat_backend/v1/cvat-backend-20261007T172202Z.tar.gz.age`. Each exact regional
version also decrypts on the recovery workstation with its existing private identity. The
disposable file restores match all 25 file hashes and exact modification times. Archive UID,
GID, and modes match the frozen manifest. Local restores use workstation ownership without
privileged `chown`. All temporary plaintext trees are removed. Periodic backup operation and an
application restore with CVAT ownership remain unqualified.

The maintained CVAT deployment patches the six pinned backend-claim consumers and rejects
missing, extra, or changed chart references before writing any template. An explicit existing
claim suppresses legacy PVC creation. The fallback keeps the original upstream behavior. CVAT
Helm revision 38 stores the verified West claims and restored replica settings. The server and
seven previously active workers are Ready. The import worker retains its demand autoscaler,
whose schedule is restored. The SAM3 shim retains its original zero replicas and now references
West. PostgreSQL and other regional database replicas retain their settings.

Authenticated CVAT reads list the nine organization tasks and 17 jobs. Task 11 serves its
existing 1,536 by 1,536 frame with the expected independently verified SHA-256. Access to the
separate owner's task 20 still returns HTTP 403. The underlying task 20 client-file bytes match
the source manifest through the West mount. No authorization setting changes for acceptance.

YOLO and SAM3 definitions and their environment probes use `cvat-backend-data-west-v1`. Hub
revision 36 contains the same 19 generated profile specifications as the candidate. Both GPU
profiles require West and compute capability 7.5 or higher. The first YOLO startup used an
SM6.1 GPU that the pinned PyTorch build cannot run on. The scheduling regression rejects that
device without permitting East placement. A new YOLO startup on a West RTX A4000 passes a real
CUDA calculation, package versions, dependency checks, packaged notebooks, and complete
read-only backend bytes. Its original home marker survives the authenticated stop and restart
with the same dynamic home claim. A missing pip-cache directory is created for UID 1000; the
repeated dependency check emits no cache warning.

SAM3 passes the same storage, package, token-file, and CUDA checks. Its home marker survives a
second startup on a West L4 GPU. Its authenticated API check then exposes a separate
[Hub response failure](../../../k8s/monitoring/incidents/2026-10-07-notebook-hub-response.md).
The scoped registry exclusion requires a new healthy-control startup before full acceptance.

The disposable CVAT task passes image import, annotation readback, consensus merge, dataset
export, and quality-report computation. Its exported archive contains the expected annotation
and image. A separate disposable webhook project passes ping and `create:task` delivery with
HTTP 204 from the tenant-owned receiver. The canary tasks, project, and webhook are deleted
with identity checks. Existing tasks remain intact.

A bounded mirror-fault check restarts the CVAT server with East, Central, and Pacific object
hostnames mapped to loopback. Direct TCP connections to all three endpoints return connection
refused. The fresh server becomes Ready and serves the existing task 11 frame with its expected
hash. The temporary host aliases are removed, and the normal server becomes Ready again. This
qualifies primary startup during an object-mirror connection fault; it does not test a regional
database outage. Temporary HTTP 503 responses during the existing restart strategy and cold
image startup are retained in the evidence.

Private evidence is in `tmp/west-file-acceptance-20261007/`. It includes immutable source and
repository baselines, source and destination manifests, copy logs, snapshot versions,
authenticated readbacks, Helm parity checks, generated profiles, failed regressions, and two
independent code reviews. The shared-file migration and notebook-home tasks now pass their
application gates. The final code gate passes lint, type checks, builds, 4,528 warning-strict
Python tests with 38 skips, and 148 Dagster tests. All 51 focused storage, profile, and
registry tests pass. Both independent v4 code reviews report no blockers. Periodic backend
backups, application restore ownership, and unnecessary worker mounts remain in the independent
CVAT backend task. The recovered Pacific CSI failure and the scoped notebook response failure
have separate investigations.
