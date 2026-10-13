# InfluxDB health recovery

Date: 2026-10-12. Parent: restore InfluxDB primary health after recurring health-probe
restarts.

## Repair

The primary runs again on its original node and claim. The bridge uses the standby-first proxy,
with writes still routed to the primary. Its corrected runtime image counts history through
six-hour queries. The complete weekly range and every hourly count remain included. The image
digest is `sha256:9d85d958429d6b6a1578083505828d86bbf19d2b379e45d767168b81f781aa60`.

Increasing primary memory to a 3,500 MiB request and 4 GiB limit does not fix the fault alone.
The resumed primary records two OOM exits while the old bridge reads it directly. Restoring
proxy routing moves the expensive reverse-history query to the standby. That query hits its 256
MiB query limit and later stalls the standby. The scheduled 20:37 UTC watchdog reports seven
passing checks and one unreachable standby. This failure keeps recovery open.

The correction splits the reverse count scan into bounded six-hour queries. It captures one end
time, covers consecutive intervals, and adds counts when an interval splits an hour. A failed
later query raises before the caller receives any partial count map. The 168-hour
reconciliation scope, gap policy, attempts, point budgets, and durable checkpoints stay
unchanged. Reverse reconciliation pauses only during diagnosis and image qualification. The
final rollout restores it through the existing `Recreate` strategy.

## Independent writer ownership proof

The first stage loses the final container exit record after acknowledged SIGINT and normal Pod
deletion. Its primary hold ends only after independent writer ownership verification.

The running standby rejects a read-only shared lock on its Bolt file with exit 1. The bounded
primary verifier mounts the original claim read-only on the original node. It acquires the same
lock and exits zero. The original metadata file has inode 131 and 131,072 bytes. Its SHA-256 is
`aca5076b29f583eb2ad07629434496b22076959f939b08e67ff3d57f83591b14`. The stopped controller and
absent original Pod prevent another controller-owned writer from starting during this check.
Normal UID and resource-version guarded deletion removes the verifier before primary resume.

The pinned
[InfluxDB launcher](https://github.com/influxdata/influxdb/blob/d4fa1941fd4adb29a556e774de426dfbab72f346/cmd/influxd/launcher/launcher.go)
closes HTTP, query, replication, and engine services before Bolt. Its
[bbolt lock implementation](https://github.com/etcd-io/bbolt/blob/v1.3.6/bolt_unix.go) requires
an exclusive lock for a writer. The live negative control verifies the same exclusion on this
filesystem. This provides database writer ownership evidence without inventing a missing
process exit record or requiring administrator access.

## Query and image qualification

The original native weekly query reports HTTP 400 with a 268,435,456-byte allocation limit. The
bounded implementation completes the same live history range without that error. The new
runtime image then completes 169 hourly buckets, including the current partial hour, and
654,546 field records. Four independent native hourly controls match exactly. The deployed
bridge source SHA-256 is `cafc9885d3cd46be39ef3a316a3401b44bc99321a9764841c3053fca87f64e9e`.

The first image control incorrectly treats an earlier live count as immutable. Delayed recovery
traffic grows the 19:00 hour from 2,465 to 3,605 fields. The bounded query and direct hourly
query both return 3,605. The corrected control compares current native hourly results and
excludes changing recent hours from its selected controls. It passes before activation. Both
temporary image verifiers are removed through guarded normal deletion.

The documented Kubernetes image builder prepares and publishes the runtime image once. Its
build Job succeeds. A long-wait observer is stopped while the native build remains active.
Bounded readbacks reconcile the same Job and registry digest. No preparation or image build is
repeated after that observer stops. Other runtime workloads retain their images.

## Data scope and validation

The database images, probes, credentials, original claims, and recovery archives remain intact.
The primary retains its larger memory budget. The standby retains its original resources. The
bridge retains its credentials, one worker, durable tables, and reconciliation settings. Only
its read route and runtime image change after the temporary reverse pause ends. Native
duplicate-row prevention remains a separate task, with the cache-drain mitigation intact.

The live SQL count comparison is not an independent native-count oracle. It excludes unknown
device IDs and reflects a different mirror checkpoint. Recent native history also changes as
queued data arrives. Retain both count tables without claiming full Timescale history parity.
The Maintenance Tasks queue records a late-reading coverage audit before any separate
historical mirror repair.

Two regression tests fail against the unbounded function, then pass against the correction.
They cover complete weekly coverage, partial-hour boundaries, quoted target identity, and
failure propagation after a successful first window. The focused resource, image, and recovery
suite passes all 39 tests with warnings treated as errors. The final `make all` exits zero. Its
main suite passes 5,215 tests with eight documented environment skips. The isolated Dagster
suite passes another 148 tests. Lint, types, and build checks pass. The first full gate catches
an obsolete direct-primary bridge assertion. The corrected test verifies proxy reads, primary
write routing, direct-primary watchdog checks, and matching database settings.

The corrected rollout starts at 20:55:42 UTC. Repeated weekly reverse cycles report no gaps and
no query errors. The scheduled 21:07 UTC watchdog passes all eight checks. Both databases are
healthy, all 105 active fields are current, both bridge watermarks are current, and replication
queues remain below their cap. Primary and standby restart totals stay at four and two after
the rollout. Historical failures remain in the traces.

The final readback spans more than 30 minutes and 22 completed reverse cycles. Both loopback
health responses finish within one millisecond. Both replication streams report zero pending
bytes. The public API returns 457 recent records, with the newest timestamp at 21:25:13 UTC.
All 61 claim UIDs and specifications match the original baseline. No temporary verification
Pods remain. Exact controller comparisons preserve database images, probes, credential
references, mounts, and other settings. The bridge comparison preserves all settings except its
authorized image, read route, and temporary reverse pause. The bridge has one worker, proxy
routing, reverse reconciliation enabled, and the qualified runtime digest.

Private native traces, immutable baselines, lock controls, guarded patches, image
qualification, query controls, build receipts, and validation logs remain under:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-12-primary-health-resume/`. The
first-stage record remains in the immutable private records snapshot under
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-12-primary-health/`.

Independent Standards and Intent reviews find no blockers or follow-ups in the frozen ten-file
implementation snapshot. Their patch SHA-256 is
`f33212c4f58a86bd61f74bb0e66e9b8ad66606180234e486c34cc3d214aa0ad6`. The final task marker
closes only this health recovery. Native duplicate-row prevention remains open.
