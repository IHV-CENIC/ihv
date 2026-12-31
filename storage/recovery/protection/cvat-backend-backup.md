# CVAT backend file backups

Three daily Jobs capture the West backend claim through read-only mounts. Each Job encrypts its
own stable file capture for the existing recovery identity. West runs at 06:07 UTC, Central at
06:17 UTC, and East at 06:27 UTC. All compute stays in West because the source claim uses West
CephFS. The object destinations use separate regional endpoints and versioned buckets.

The [CronJobs](../../k8s/cvat-backend-backup.yaml) use the pinned recovery image and existing
S3 credential references. They run as UID/GID 1000 with one CPU, 2 GiB RAM, and 1 GiB temporary
storage. They have no Kubernetes token, privileged container, or taint toleration. Maintained
node exclusions apply. Each run has a fifteen-minute deadline and one retry. The backup prunes
only after it verifies the new copy, so a failure after the prune can add one more archive pair
for that day.

## Capture and publication

The [backup module](cvat_backend_backup.py) captures all entries, including empty directories,
in the backend tree. It requires `data`, `keys`, `logs`, and `tmp_storage`. It rejects links,
nonregular entries, enumeration failures, and changes between the initial and final
inventories. It verifies every archived file hash and records numeric UID/GID, mode, and exact
nanosecond modification time. It limits source content to 256 MiB and the inventory to 10,000
entries. Archives and ciphertext must each fit within 260 MiB. These limits leave room within
the bounded scratch volume. Growth beyond a limit fails the Job and requires capacity review.

The [publication module](cvat_backend_publication.py) owns encryption, the publish order, and
private receipts. Both the archive CLI and coordinated capture use this owner. It verifies the
pinned public recipient before encryption. The private identity stays on the recovery
workstation. It never enters a Job, ConfigMap, or archive. Temporary plaintext and ciphertext
disappear when the Job's private scratch volume disappears. The shared
[archive pair retention owner](archive_pair_retention.py) prunes older pairs for this backup
and for the alert-audit backup. The shared [exact-version readback](../s3_exact_version.py)
checks each stored object.

A unique archive goes under `_backups/cvat_backend/periodic/v1/`. Publication requires enabled
bucket versioning and a private ACL. Its filename includes the complete ciphertext SHA-256. The
publisher rejects bytes that differ from that name before any upload. All three endpoints
accepted a repeated conditional PUT in isolated tests. The code therefore treats that header as
a request hint and relies on content identity and exact object versions. A full readback of the
returned version must match ciphertext bytes and SHA-256. Anonymous access must return
HTTP 403. Only then does the Job publish a private receipt and verify its exact version. The
receipt records the archive version, ciphertext hash, inventory hash, file count, and source
byte count. It contains no plaintext keys or file paths. Failure diagnostics report only the
stage and error type, to avoid SDK credential disclosure.

Each region retains the verified current pair and its newest 29 other complete archive/receipt
pairs. It preserves all versions of those retained names. Retries can create extra versions
without creating another archive pair. Pruning names exact object versions and stays inside the
periodic prefix. It preserves unknown keys, unversioned objects, incomplete pairs, and the
original October 7 migration snapshot. A failed capture, encryption, readback, privacy check,
or receipt check cannot prune prior backups.

Central read requests retry an HTTP 302 only when its Location exactly equals the original
HTTPS request URL. The supported reads are bucket versioning, object HEAD, exact-version GET
and version listing. At most three requests occur, with delays of 0.25 and 0.5 seconds. The
client never follows that self-redirect. Other targets and PUT requests keep their existing
behavior. The archive, receipt, privacy and retention checks remain required.

Central retention verifies removal of each selected exact version. A self-redirect stops SDK
redirect handling. A repeated delete requires readback that confirms the same version is still
present. An explicit not-found response confirms removal. Unknown readbacks and mismatched
version identities stop retention. At most three versioned DELETE calls occur. Retention never
issues an unversioned deletion.

This is a stable file capture. It does not hold a coordinated PostgreSQL, Redis, or ClickHouse
snapshot. Live application writes can prevent capture. Even a successful file capture does not
prove a consistent application recovery point. The receipts explicitly leave application
restore qualification false. Preserve the separate database recovery work and qualify a
coordinated application restore before claiming complete CVAT recovery.

## Coordinated capture failure logs

The coordinated backup uses the shared Python failure wrapper in command-log-only mode. It
keeps its Kubernetes token disabled and its source mounts read-only. On failure, the wrapper
uploads command output and target metadata beneath
`_logs/pod/ihv-cenic/<pod-name>/<UTC-timestamp>/`. It preserves the child exit code and the
existing timeout. Successful commands do not upload failure logs.

The pinned backup image includes the wrapper package. The downward API supplies the Pod
identity without an API request. The backup producer reports only sanitized failure details;
the wrapper does not serialize environment credentials. Wrapper email alerts stay disabled. The
existing Prometheus notification policy still applies.

## Deployment

1. Install the reviewed code and suspend the new schedules:

   ```bash
   ./storage/recovery/protection/deploy_cvat_backend_backup.sh --suspended
   ```

2. Run one manual Job from each CronJob. Keep its destination schedule suspended.
3. Verify Job completion, its receipt, and the complete regional ciphertext readback.
4. Verify decryption and restore on disposable storage.
5. Enable the maintained schedules:

   ```bash
   ./storage/recovery/protection/deploy_cvat_backend_backup.sh
   kubectl apply -f k8s/monitoring/ihv-cronjob-alerts.yaml
   ```

All three CronJobs use the pinned backup image. Publish a new image after a source change and
update the three image pins before deployment. Existing Jobs keep the image or code volume from
their original template.

Before another manual run, suspend its destination schedule and verify that no Job remains
active. `Forbid` serializes scheduled Jobs only. Restore the saved schedule state after the
manual run. A manual Job does not prove natural scheduling or update the CronJob's success
record. Verify the first natural daily Jobs separately.

Failure and near-deadline checks cover all three CronJobs. Last-success checks use a 30-hour
grace from creation before the first success. Suspension suppresses the freshness alert. Verify
loaded Prometheus rules and retain notification delivery as a separate check.

## Restore

Download the receipt and its exact archive version from the selected regional endpoint. Check
the ciphertext byte count and SHA-256 before decryption. Use the workstation's existing private
identity with `age --decrypt`. Keep decrypted output inside private disposable storage.

```bash
python3 storage/recovery/protection/cvat_backend_backup.py restore BACKEND.tar.gz NEW_DIRECTORY
```

The restore command verifies every archive member before extraction. It rejects traversal,
links, duplicate members, missing parents, extra entries, and hash or metadata differences. It
publishes only into a new directory. Default restoration uses workstation ownership while
preserving modes and exact modification times.

Use `--ownership` only on disposable recovery storage where the process can set the recorded
UID/GID. This option restores archive ownership and verifies it after extraction. Never restore
onto either production backend claim. An ownership check alone does not prove an application
restore. Attach the restored tree to an isolated CVAT recovery instance with a matching
database, then verify task references, frame reads, keys, and annotation/export behavior.

## October 8 qualification

See the
[October 9 natural-run verification](../../../tmp/tasks/storage/recovery/task-status-verification-2026-10-09.md)
for the completed first daily Jobs and fresh exact-version regional readbacks. East and Central
coordinated application restore now qualify the retained nine-task point. The first natural
East coordinated capture also passes. See the
[October 12 closeout](../../../tmp/tasks/storage/recovery/cvat-natural-capture-closeout-2026-10-12.md).

Three manual Jobs from the exact CronJob templates completed on October 8. Each captured 26
files totaling 23,662,308 bytes. All three inventories matched SHA-256
`3b9d036e5f747b5dca71c922fc51de4ae0dc571ca1c1430fdf91c2161cc5848f`. Each region returned a
distinct encrypted object version and a verified private receipt. Independent workstation
downloads verified every receipt, exact ciphertext version, decrypted archive, file hash, and
metadata record. All three local restores passed.

An East archive also restored onto a disposable 2 GiB West RBD claim with numeric ownership. A
fresh read-only process in the pinned CVAT image ran as UID/GID 1000 and read every restored
file. It matched bytes, UID/GID, modes, empty directories, and exact nanosecond timestamps.
This qualifies file access under CVAT ownership. It does not run a restored CVAT server against
a matching isolated database. All temporary ownership Jobs, Pods, the check ConfigMap, and the
claim are absent. All 110 original claim identities and specifications match. Original IHV
Deployment and CronJob identities and specifications match. Active CVAT backend replicas stay
healthy, and the import worker retains its original zero replicas.

The first ownership probe created no Pod. Admission rejected its explicit Linux capability
additions. The replacement used the standard container defaults already used by CVAT's
permission initializer. It mounted only disposable storage. A separate Python SDK cleanup
request failed certificate verification before deletion. The existing verified `kubectl`
transport sent the same UID/resource-version guards. No certificate verification was disabled.
The failed evidence remains, and a maintenance task retains SDK certificate qualification.

The initial aggregate gate passes 4,663 warning-strict main tests with eight existing skips and
148 Dagster tests. The ciphertext-name regression failed before its repair. All 60 focused
tests pass with the updated code. Its type and lint checks pass, and both independent reviews
pass. The final aggregate rerun passes format, lint, type, and build checks. It then stalls at
98 percent in the unchanged Windows PowerShell mount test. The run is terminated and returns
exit code 2. It is not a completed aggregate pass.

A minimal PowerShell command also times out after five seconds. A process sample waits in
`statfs`. Bounded filesystem checks pass on the local disk, S3 mount, and SMB mount. The CephFS
WebDAV mount times out. Authenticated endpoint HEAD and quota requests also time out. Its
server Pod is Ready, which does not qualify endpoint access. Cache logs report zero files,
active cache users, pending uploads, and uploads in progress. The documented graceful stop logs
an unmount, but the cached mount entry and kernel waits persist. Restart and direct unmount
attempts do not recover it. The original LaunchAgent configuration and cache remain intact. A
separate priority task retains mount and endpoint recovery at that point. No reboot was
performed.

The subsequent
[mount recovery](../../../tmp/tasks/storage/recovery/cephfs-webdav-recovery-2026-10-08.md)
verifies the managed macFUSE mount, complete file hashes, writeback, and PowerShell completion.
The post-recovery aggregate exits zero with 4,665 warning-strict main tests, eight existing
skips, and 148 Dagster tests. Format, lint, type, and build checks pass. This closes the local
aggregate blocker while retaining the failed run and unresolved transient cause.

Promtool validates all thirteen rules. Prometheus loads all four relevant failure, freshness,
and deadline rules with healthy evaluations. The failure alert uses its loaded failure record.
No backup alert is active. Notification delivery was not tested.

All three isolated retention fixtures preserve thirty complete archive pairs, the pinned oldest
pair, and unknown or incomplete objects. West and Central each verify 62 retained versions.
East verifies 63 because one retained archive has an additional identical noncurrent version.
The original harness incorrectly required exactly two versions per pair. Its failed assertion
remains in the evidence. Counting complete pairs and verifying every retained version passes.
An East cleanup request later hits a ten-second read timeout. Exact-version batch deletion
removes the remaining 42 fixture versions. All three retention fixture prefixes are empty. This
failure does not identify the endpoint or network cause.

Separate controls send the conditional header on two PUTs to each regional endpoint. All six
requests return HTTP 200 and create versions for both different payloads. A controlled East SDK
retry also creates two identical versions. The retry test is diagnostic only. It proves a
possible mechanism for the earlier extra version; that write's historical retry trigger was not
recorded. Content-hash names and pre-upload hash checks now protect archive content without
relying on conditional creation. A maintenance task retains the audit of other S3 writers. The
conditional and controlled-retry fixtures are absent.

Three fresh Jobs from the updated immutable code and exact templates also pass. Their
independent downloads, complete hashes, decryption, metadata, and local restores match. All
three filenames match their complete ciphertext hashes. The capture, restore, ownership, and
encryption functions remain unchanged from the isolated ownership proof. All new inventories
match that qualified fixture.

The three daily schedules are enabled with the reviewed immutable code and qualified regional
runtime checks. Activation preserves their identities and changes only suspension. A fresh
check preserves all original claims and IHV controllers. The final post-recovery aggregate gate
passes. The October 9 verification completes the first natural daily-run gate. Later East and
Central application drills and the first natural coordinated capture close the recovery-copy
qualification. Production promotion remains separate. Evidence for the original checkpoint is
in `../../tmp/ihv-health-evidence/2026-10-08-cvat-periodic-backups-20261008T141109Z/`.

The separate
[worker mount cleanup](../../../tmp/tasks/storage/recovery/cvat-worker-mounts-2026-10-08.md)
scopes source access to the server and import worker. Its guarded chart helper repair and
pinned render pass. Seven bounded Deployment patches remove source mounts while preserving
other settings. All seven new worker Pods are Ready. Fresh import, annotation, export,
consensus, quality, and webhook checks pass. The aggregate passes 4,672 main tests and 148
Dagster tests with eight existing skips. Original controllers and claims are preserved. The
Helm release record stays unchanged at revision 38. Use the maintained chart and values for the
next normal deployment.

## October 9 partial application restore

October 9 partial application restore: the East archive restores 26 files with hashes,
metadata, and numeric ownership. All 69 restored PostgreSQL table hashes match the source. The
restored API authenticates with its restored keys. Task 19 shape state matches by persistent
ID, with response ordering treated separately. Frame reads and export remain unverified. We
stopped this drill. All four disposable resources are absent. No production CVAT controller,
claim, routing, or task was changed. Source queues were empty before the database export.

Evidence is in
`../../tmp/ihv-health-evidence/2026-10-09-cvat-coordinated-restore-20261009T193819Z/`.

## October 9 completed application restore

The resumed isolated restore matches all 69 database table hashes and all 26 backend files,
including numeric ownership. All nine organization tasks pass authentication, metadata, and
annotation parity. All 17 complete boundary frames match saved hashes and decode. A disposable
annotation write and dataset export also pass. All four fixture resources are absent.
Production routing, controllers, and all 113 original claims stay intact.

The fixture stages 217 exact West cloud object versions before blocking external object access.
All 217 corresponding East keys are absent. This qualifies the tested application restore with
recovered cloud inputs. Independent regional cloud copies and coordinated production recovery
remain open. A separate maintenance task retains the conditional `/api/auth/rules` ASGI
response-length error. See the
[completed drill and limits](../../../tmp/tasks/storage/recovery/cvat-application-restore-2026-10-09.md).
