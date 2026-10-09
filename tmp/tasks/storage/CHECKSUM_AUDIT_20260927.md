# First scheduled checksum audit

The Mac Studio started its first scheduled Sunday checksum audit at 2026-09-27 11:00:05 UTC
(04:00 local). Its state file said `running`. PID 34837 was still active at the live check. The
audit log showed an active `rclone check` after more than three hours. The scheduled run
started and wrote its state. Neither comparison had finished at this check.

At 2026-09-27 14:22:54 UTC, the archive watchdog reported `checksum-audit` as a separate,
healthy check with a running state. It also reported `nightly-upload` as healthy with
`status=ok`. The nightly upload state kept its 09:11:05 UTC completion time, before the audit
started. The states and watchdog checks are in
[the readback evidence](../../../storage/checksum-audit-2026-09-27-evidence.json), SHA-256
`e42a3912b9ebc92438a269a09de024170fa324a6e823673df7b46e9fede7fe1c`. The two alerts remained
separate at that check. The full watchdog report had other failed checks. The checksum audit
was still running.

The raw comparison finished at 2026-09-27 09:52:39 Pacific time after 5h52m33s. Its log reports
488,806 matching files, 3.092 TiB read, and zero differences. The complete `raw.txt` contains
488,806 `=` lines and no other result markers; its SHA-256 is
`573d4c65bcc02a77861b2b1ca2aef324d99500f619b1de94ce0ad6f6d70a4d73`. At 2026-09-27 17:40:49 UTC,
the audit state was still `running` while the sorted comparison proceeded. The growing
`sorted.txt` contained only `=` lines at that check, but is not a terminal result.

## Terminal review

The audit ended at 2026-09-28 06:48:30 UTC with `status=failing` and exit code 1. The raw
report has 488,806 matching lines and no differences. The sorted report has 242,886 matching
lines and six local-only (`+`) lines. All six name the MRK and first five-image family of July
3 `DJI_202607031255_005` under the Studio's F path. The full sorted report has SHA-256
`6fa939584cd4d001629f989b19289dba4289fc7f9496b9e6ef7083b4bc3f862c`; the raw hash above still
matches.

The reviewed S3 partition moved those six objects to I before this audit began. Current S3 has
six objects in I and the 15 video and mission-log objects in F. The Mac Studio external tree
has all 21 objects under F and no I copy. Its NVMe sorted tree has no copy of this set. Each of
the six external F files has the same SHA-256 as its current S3 I object. The failure is a
durable path mismatch, not a lost file or changed content. The separate nightly upload was
running at review time and held the media-tree lock. Move no files while it runs.

After the upload releases its lock, align the six external files from F to I under the local
media-tree lock. Recheck hashes and both S3 prefixes first. Remove any F keys recreated by the
upload only after verifying the I objects. Keep all 15 video and mission-log files under F.
Then run a targeted content comparison and check the next scheduled audit. The
[terminal review archive](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/checksum-audit-20260927/terminal-review.tgz)
has SHA-256 `db9f191bc8750b43712845cdc25d124a201fb129e2ad179085aa805bf897a688`. Direct S3
readback matched. It contains both full reports, the audit log and state, exact S3 identities,
Studio location and content checks, and the review script.

## July 3 path alignment

On September 28, the nightly upload had finished, but the Studio media-tree lock was briefly
held by its upload bisync. After that lock released, we verified the exact 21 local F filenames
and six S3 I filenames. Fresh full SHA-256 reads matched every local F photo/MRK file to its S3
I copy and to a duplicate F key recreated by the upload. We acquired the local media-tree lock
and moved only those six local files into I. The 15 video and mission-log files stayed in F. We
then acquired the shared S3 operation lock, checked all 27 current S3 object versions against
the preflight, and deleted only the six duplicate live F keys. Their former versions remain in
version history.

Final live inventories match across Studio and S3: 15 F files and six I files. A fresh full
SHA-256 read of the six Studio I files and six S3 I files matched all six recorded digests.
This resolves the July 3 path mismatch; the next scheduled checksum audit remains a separate
confirmation of the scheduled path. The
[alignment evidence](s3://ihv-cenic/IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/july3-f-i-alignment-20260928/alignment-evidence.tgz)
has 6,586 bytes and SHA-256 `5b4a718885cbbe9ac4df79471a59ec62c3e8b5ede3db106cc3a3e958e3c03f66`.
Exact S3 readback matched. It contains the preflight and final inventories, hashes, guarded
scripts, and local and S3 operation receipts. It also records the six old F versions and the
current delete markers.

## Full audit after path alignment

The installed Mac Studio LaunchAgent started a full read-only audit at 04:50:03 UTC on
September 29. It finished at 20:37:32 UTC with `status=ok`. Launchd records exit status 0, and
the audit process has ended. The state file is
`~/Library/Application Support/IHV/checksum-audit-state.json`.

The raw `IHV_UPLOAD` check found zero differences and 506,094 matching files. The sorted
`IHV/SORTED` check found zero differences and 242,892 matching files. Both complete reports
contain only `=` match markers. The reports are under
`~/Library/Logs/ihv/checksum-audit/20260929T045003Z/`. The raw `raw.txt` SHA-256 is
`5c8cd6039474bf9f326d2dabfb2cc945cdbffaa70498789934e32ef00c571146`. The sorted `sorted.txt`
SHA-256 is `0c2cbb55fa49072aff4215a239baba8a5e4e051adc8039a5086f7fed500a2593`. The audit log
ends with `OK: content audit complete`.

At 13:58 UTC on September 30, the cluster deadman read a fresh Mac Studio heartbeat. It
reported `watchdogHealthy=true` and `failedChecks=[]`. This confirms that the independent
checksum check cleared after the full audit. It does not change the September 27 failed result.

## Next scheduled audit verification

Fresh October 9 Studio reads verify the next Sunday audit, started October 4 at 11:00:04 UTC.
Its saved terminal state is `ok`, completed October 5 at 02:37:01 UTC. Both complete reports
contain only match markers: 506,094 raw files and 242,892 sorted files. All six repaired July 3
I paths and 15 retained F paths match. This closes the separate scheduled-confirmation task.

The raw report has 71,495,546 bytes and SHA-256
`8c7b5616321af04510b5842ec85d8a9eddbff6d9d16e05ab777fc895367e3dbd`. The sorted report has
22,872,522 bytes and SHA-256
`a70da3dd52048912a4579f1fc416f49f4ac987385602da8ef6414573d162d03b`. See the
[verification record](recovery/task-status-verification-2026-10-09.md).
