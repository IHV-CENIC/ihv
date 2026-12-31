# Daily shared-media copies

West remains the active shared-media filesystem. The existing S3-to-CephFS refresh runs daily
at 02:00 UTC. The East and Pacific copy jobs run independently at 10:13 UTC. Each copy reads
the entire West claim through a read-only mount. Application Pods continue to use West and do
not mount the regional copies.

| Role                | Claim                     | Storage class         |
| ------------------- | ------------------------- | --------------------- |
| Active source       | `ihv-data-cephfs-west-v1` | `rook-cephfs`         |
| East destination    | `ihv-data-cephfs-east-v1` | `rook-cephfs-east`    |
| Pacific destination | `ihv-data-cephfs`         | `rook-cephfs-pacific` |

Both destinations keep the source paths at the filesystem root. Pacific updates its existing
files in place. Source deletions do not remove destination files. A receipt identifies the
exact selected file set for recovery. Extra retained files are outside that set.

## Copy and verification

The [command](recovery/mirror/shared_media_mirror.py) runs one of three roles. The copy is in
[`shared_media_writer.py`](recovery/mirror/shared_media_writer.py), and the proof readers are
in [`shared_media_verification.py`](recovery/mirror/shared_media_verification.py). The command
runs the independent readback itself. The copy and the readback use the lock and the checksum
comparison in [`shared_media_destination.py`](recovery/mirror/shared_media_destination.py).
Each role reads and writes the `.ihv-mirror` control folder with the names, path checks, and
JSON-line record format in
[`shared_media_records.py`](recovery/mirror/shared_media_records.py).

Before a copy starts, [`ceph_preflight.py`](recovery/mirror/ceph_preflight.py) asks the public
NRP Prometheus whether a Ceph cluster in `IHV_CEPH_PREFLIGHT` reports `PG_AVAILABILITY`. The
variable names the Ceph namespaces of the source and destination claims: `rook,rook-east` for
East and `rook,rook-pacific` for Pacific. A flagged cluster stops the copy with status 3. From
December 22 to 30, each Pacific run stalled with 5 incomplete placement groups and held its Pod
until the 20-hour deadline. When Prometheus gives no usable answer, the copy starts.

The worker rejects links, special files and paths that its checksum format cannot represent. It
requires the `IHV` and `IHV_UPLOAD` directories. The production source must contain at least
seven TiB of regular files. An incomplete or unreadable inventory fails the run before
transfer.

Before transfer, the writer checks every destination directory under the exclusive lock with 16
workers. Each directory listing gives the type of its entries, so a file needs no separate stat
call. This check also covers retained paths outside the current source inventory. An unreadable
directory, an unsafe path, a link, or a special file stops the copy.

The worker first copies new or changed files. It then captures the complete current source
inventory. It reuses each stored proof whose source file and destination file keep the same
identity: size, modification time, change time, and inode. It reads the East identities with 32
workers, because each uncached read waits for one round trip across the country. For every
other file, it calculates the SHA-256 checksum of the source file, reads the destination file,
and compares the checksum. It repairs missing or different files through a separate retained
version directory for each pass, then verifies those files again.

If West changes during verification, the worker keeps proofs for the unchanged files. It checks
additions and replacements in the next pass. Without a verification relay, a batch reads the
identity of its own files after the checksums and again after the comparison. A relay run reads
one full inventory after its readers finish. One full source inventory at the end of each pass
finds new, changed, and removed files and new directories, and it rejects a link or special
file. A removed source file stays at the destination and leaves the receipt. After three
verification passes, the run fails if any current source file or directory still needs
verification.

Without a verification relay, the worker checks the files of each pass in batches in path
order. A batch ends before a file that would make its estimated read time pass 30 minutes, or
at 100,000 files. A file whose estimate alone passes 30 minutes is a batch by itself. The
estimate adds 10 milliseconds for each file and 1 second for each 12 MB, from the batches of
December 9 and 10. At those rates a failure loses 30 minutes of reads or less, or the reads of
one large file. The file limit keeps the memory of the comparison near 0.2 GiB, because each
file adds about 2 KB. Set `--proof-batch-seconds` or `--proof-batch-files` to change a limit. A
relay run checks each pass as one batch. After each batch, the worker adds the new proofs to
`.ihv-mirror/proofs.jsonl`. A run that stops at its deadline keeps the proofs of its finished
batches, and the next run checks only the other files. The East writer Job starts a replacement
Pod after a failure, up to 6 times within the deadline. A replacement writer loads the saved
proofs and continues with the next unproven batch. The waits between retries start at 10
seconds and double, about 10 minutes in all, so a replacement also waits out the CephFS session
of a lost Pod that still holds the destination lock. A Pod that node remediation evicts does
not count as a failure. A damaged line ends the proof store, and the run checks the files of
the later lines again. If the store header is invalid, the run uses no stored proofs and checks
every file. The independent reader still reads every destination file against the receipt. To
make the next run check one destination file again, change its modification time with `touch`.

A run does not read an unchanged West file again after its proof exists. The proofs protect
against changed files and media errors, but not against a person who writes to the East claim
and edits both a file and its proof line.

The worker stores receipts, proofs, its lock and retained versions under `.ihv-mirror/` on each
destination. This path is reserved and must not exist on the West source. Files retain their
paths, bytes and modification times. These copies do not reproduce filesystem ownership, ACLs
or an atomic filesystem snapshot.

An exclusive filesystem lock protects each destination. Native child processes inherit the
lock, so a terminated controller cannot release ownership while its child still writes.
Independent readers take a shared lock. Overlapping operations fail without starting another
writer. `Forbid` also prevents overlapping scheduled runs to the same destination.

Each claim has a ten-TiB quota. The worker reserves 256 GiB and caps transferred bytes against
remaining space. It retains replaced versions without automatic pruning. Capacity exhaustion
fails the copy and preserves the previous success receipt. Review retained versions and growth
before expanding capacity or removing a verified historical copy.

## Install and seed

Install the immutable worker and suspended schedules:

```bash
bash storage/recovery/mirror/deploy_shared_media_mirror.sh
```

The installer creates the East claim. It uses the existing Pacific claim. A new schedule starts
suspended, and an existing schedule keeps its live suspended state, through
`k8s/jobs/apply_keeping_suspend.sh`. Both schedules are enabled. East passed its independent
readback on December 12. On December 22 we enabled the existing Pacific schedule early to run
the deferred seed. Pacific still needs a full receipt and independent readback before we can
rely on it for recovery. The pinned native mirror image contains the worker, Python, and
rclone. The Pacific copy Pod receives no S3 credentials or Kubernetes API token.

Verify source and destination identities before creating an initial Job. Confirm that no writer
holds the destination lock. Create one seed from each suspended CronJob. The first
multi-terabyte seed can need more than one day. Keep its original Job identity when observing
it. A client timeout does not stop the Job or authorize another writer.

Each daily Job has a twenty-hour limit. A separately reviewed initial seed can have a
seventy-two-hour limit. Failed or interrupted copies retain completed files and old versions. A
later qualified attempt can reuse those files. It must still verify every selected byte before
publishing success.

Keep new schedules suspended until their seed and independent readback pass. The generic
CronJob reliability rules cover terminal failures, approaching deadlines and thirty hours
without success after activation. Destination failure must not stop the West refresh or the
other regional copy.

## Opt-in parallel verification

The copy command can distribute the full checksum pass across read-only workers. The current
manifests use the local verification path. A coordinated run passes `--verification-session`,
both claim UIDs and the reader counts to the copy command. Use a unique session in the same
format as a mirror run ID. The writer assigns a separate run ID to its retained versions and
final receipt. Set `--verification-timeout` in seconds for the whole verification session.

Each worker runs `read-shards` with the same `--verification-session`. Set `--proof-role` to
`west` or `east` and `--reader-slot` to its zero-based slot for that role. Pass its input claim
UID with `--claim-uid`. Mount that claim read-only at `--source`. Mount the destination
subdirectory `.ihv-mirror/verification` at `--relay-root`. Set up this control directory before
starting the reader Pods.

An external Job controller can pass `--proof-round` to limit a reader to one numbered round.
Start later readers after the writer publishes the new assignments. The reader verifies its
earlier reports and exits after it writes or verifies the requested proof. A missing earlier
report stops the reader. After a successful writer close, retries can verify retained reports.
They cannot produce a report for a missing assignment. The generated schedules use readers that
stay until the writer closes.

The writer publishes the exact assignments while it owns the existing destination lock. Each
worker reads its assignment and publishes one receipt. The East worker reads a session marker
on its data mount. The writer checks each East file identity against its own destination view.
It reconciles the receipts against a fresh West inventory and verifies every repair before
publishing the normal success pointer. Keep the readback in a separate destination-only Job.

The relay retains session plans and reports under the control directory. Account for them in
the claim's space budget before enabling a daily schedule.

### Render a coordinated schedule

Use the published `s3-mirror` GitLab CI receipt for the current build inputs. Supply distinct
eligible node names for each reader role. For Pacific, use `ihv-data-cephfs` as the destination
claim and set `--region pacific`.

```sh
kubectl -n ihv-cenic get pvc ihv-data-cephfs-west-v1 ihv-data-cephfs-east-v1 \
  -o json > live-pvcs.json

.venv/bin/python -m storage.recovery.mirror.shared_media_schedule \
  --region east --ci-receipt image-receipt.json --claims live-pvcs.json \
  --west-node "$west_node_1" --west-node "$west_node_2" \
  --mirror-node "$east_node_1" --mirror-node "$east_node_2" --mirror-node "$east_node_3" \
  --output mirror-schedule.json
```

The output contains the existing writer and two indexed reader CronJobs. All three are
suspended. Each reader Pod requests and limits one CPU and 2 GiB of memory. The writer requests
and limits two CPUs and 4 GiB of memory. The reader anti-affinity applies to Pods in the same
Job. West readers use `us-west`. Destination readers use `us-east` for East and `us-west` for
Pacific. The workers derive one session from the native scheduled Job name and destination
claim UID. Prepare `.ihv-mirror/verification` on the destination before the reader Pods mount
it. Use an explicit session ID for manually created Jobs.

Check the live claim UIDs and review the rendered plan before applying it. Qualify the writer,
both reader Jobs, and the independent destination readback before daily activation.

### Launch one proof round at a time

Use this opt-in operator command from a host that mounts the destination relay. Keep the
persistent-reader schedules suspended during this test. Start the reviewed writer by its
CronJob schedule. Use the same rendered plan and exact native writer Job UID on each call.

```sh
.venv/bin/python -m storage.recovery.mirror.shared_media_rounds \
  --context nautilus --schedule mirror-schedule.json \
  --writer-job "$writer_job" --writer-uid "$writer_uid" --relay-root "$relay_mount"
```

The command prints the indexed reader Jobs for the newest published assignment. Add `--launch`
to create those Jobs. Repeat after each new assignment. The relay binding must contain the
current writer UID. Existing Jobs must match the reviewed image, mounts, owner and arguments.
Launch waits for earlier reader Jobs to complete. The writer's remaining time limits both the
reader Job and its proof deadline. The writer's terminal receipt and an independent
destination-only readback still qualify the mirror.

## Independent readback

Use the matching [East](k8s/ihv-data-cephfs-east-readback.job.yaml) or
[Pacific](k8s/ihv-data-cephfs-pacific-readback.job.yaml) reader template. Use the producer's
mirror image digest. For an existing producer with a code mount, compare the checksums of the
worker files with the files in the reader image. Set `--expected-receipt-sha256` to the digest
from the completed producer. Give each diagnostic Job a unique name.

The reader mounts only its destination, read-only. It has no West mount, storage credential or
API token. It verifies the pinned receipt, every selected file's size and complete SHA-256
checksum, and the recorded directories. A successful copy command or matching file count is
insufficient for this gate.

The East reader is an Indexed Job of 32 Pods. With `--shard-count`, each Pod reads only the
receipt paths whose SHA-256 gives its `JOB_COMPLETION_INDEX`, so the 32 Pods read each path
once. Each Pod still checks the format of the whole receipt. A failed Pod repeats only its
share, up to 3 times. Four Pods run at a time with 8 checkers each. On December 10, probes on
an East node read the claim at 68 to 74 MB/s with 32 readers. A full read of 8.9 TB thus takes
about 25 to 37 hours, so the Job deadline is 48 hours. The reader Pods hold the shared lock,
and the writer takes the lock without a wait. Keep the writer schedule suspended until the
reader Job ends. The gate passes only when every index completes for the same receipt digest.
Each Pod prints one JSON result line and also writes it to its termination message, so the Pod
status keeps the result after the node drops the container log. Read it with
`kubectl get pod <pod> -o jsonpath='{.status.containerStatuses[0].state.terminated.message}'`.

After the independent reader passes, verify the original CronJob identity and complete
specification. Change only its suspended state, and record the new state in the repository
manifest. Preserve the 10:13 UTC schedule, limits, source mount and destination claim. Record
the qualified receipt and the next natural run. A regional file copy does not establish
application failover or database recovery.
