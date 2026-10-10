# Central Influx full-backup qualification

## Scope and current result

The staged backup and independent readback remain successful under their original Job UIDs. The
archive contains 92 files and all 89 referenced shards. Every gzip stream completes. All 15
removed-shard warnings match empty shard groups in that archive manifest. See the
[metadata recovery and readback record](influx-central-metadata-recovery-2026-10-10.md).

Job `influx-central-full-restore-20261010` has UID `92ae6ddb-2573-4560-99b4-554f71dc054d`. Its
Pod has UID `61e051a6-807a-4f25-aeff-8e4b2198f0f3`. Both containers reach running readiness.
The restore container exits 1 at 12:19:20 UTC, before any restore. All 92 archive hash guards
pass first. Its log reports `--full restore cannot be limited to a single org or bucket`. The
read-only historical inventory completes, and the parity container records native restore
failure. Both containers exit 1. The original Job becomes Failed at 12:23:43 UTC. The isolated
native full restore and query comparison remain unqualified. The daily Central full-backup
schedule stays suspended until this gate passes. No production database, route, replication
setting, credential, claim, or node pin changes during qualification. Existing full backups
remain untouched.

## Native fixture and comparison

The one-off Job uses the existing Central claim read-only on `nrp-c16.nysernet.org`. Both
volume and container mounts are read-only. The native restore and Python audit use the pinned
images already qualified during metadata recovery. They retain the existing Secret references.
Neither container receives a Kubernetes API token. Both containers write only to disposable
local volumes. The isolated database listens on `127.0.0.1:8099` and has no Service.

The native container verifies all 92 compressed file hashes before `influx restore --full`. Its
CLI configuration and database stay in local scratch storage. Its exit trap stops the local
database and removes its scratch directory. The Job has a one-hour deadline and zero retries.
Readiness, query, and audit-completion waits are bounded. After the audit, a 300-second handoff
holds its container for evidence export. A missing verified-export marker fails the container.
The one-hour Job deadline still bounds the whole fixture. The native database stops when the
audit ends. Its cleanup does not depend on the evidence handoff.

The audit compares every captured bucket prefix through that restored bucket's latest point.
Its stop boundary is one nanosecond after that timestamp. Newer live writes fall outside the
captured snapshot. Empty restored buckets compare through the backup metadata timestamp. The
first interval begins in 1970, before every archived shard group. Later intervals follow the
existing monthly or weekly comparison pattern.

Each comparison retains timestamps, measurements, fields, native value types, values, and all
tags. It rejects malformed schemas, unexpected defaults, changing series within a CSV table,
and duplicate identities. Only the existing DS18B20 `327.6` sentinel exclusion applies. Raw
source records remain unchanged. Counts alone cannot pass this comparison.

The same read-only audit records hashes, byte lengths, modes, owners, and modification times
for the original `full` subtree. That inventory supports preservation before normal retention
resumes. The current Job performs no history rename or removal.

## Validation and remaining gates

Python compilation, Bash syntax, offline comparison fixtures, and server admission dry-run
pass. Fixtures cover value, native type, tag, and timestamp comparisons. They also reject
truncated CSV, unexpected annotations and defaults, changing table series, and duplicate
identities. Empty results and the exact sentinel exclusion pass their fixtures.

One preparation control expects an optional volume-level `readOnly` key in the previous
metadata template. It stops before creating a native object. The corrected fixture explicitly
sets that key and retains both read-only container mounts. The failed control is preserved.
Both review axes clear the fixture and bounded handoff. Both also clear the concrete exporter
after its embedded newline correction. Host and embedded remote Python compilation pass before
execution. The exporter writes only an ephemeral inventory and release marker in the disposable
volume.

The attached exporter streams raw CSV, comparison reports, and the historical inventory. It
checks every archived file hash and size, plus each declared CSV receipt, before private atomic
publication. It checks the original Pod UID before export and before releasing the handoff. A
failed export preserves its partial artifact and errors. No automatic retry runs.

The original export verifies two files totaling 313,256 bytes. They contain the failed report
and historical inventory. No query window runs, so there are no raw CSV files to export. The
report retains `verified: false`. The original `full` subtree contains 1,214 files totaling
3,130,667,856 bytes. Its canonical inventory SHA-256 is
`228d74fb2a6afde662b632cf7b3eada8b9a6308f7d722c25d5e229a6fa57d788`. The archive is
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-influx-central-full-raw/`. This
inventory does not yet preserve the subtree outside normal retention.

A corrected fixture clears inherited organization, bucket, and active-config variables only for
the full restore command. It uses a distinct, asserted-absent CLI configuration path. The setup
configuration and audit organization remain available to their other commands. The existing
token and literal loopback host stay intact. Bash syntax and server admission pass. Both
correction reviews have no blocker. Corrected native execution remains open. Review receipts
appear below. Keep the original failed attempt and its evidence. Do not launch the corrected
Job before the original Job reaches a terminal state. The
[official CLI reference](https://docs.influxdata.com/influxdb/v2/reference/cli/influx/restore/)
describes the configuration-path and full-restore options. This is a command correction, not an
infrastructure diagnosis.

Full restore, complete captured-prefix parity, historical full-backup preservation, guarded
daily resumption, and durable evidence capture remain open. These checks do not prove regional
infrastructure repair, unavailable-writer fencing, or production promotion readiness.

Private scratch: `/tmp/ihv-influx-central-full-20261010/`.

```json
{
  "checkpoint": "Corrected attempt launched after original terminal failure and verified export",
  "job": "influx-central-full-restore-20261010-v2",
  "jobUID": "ee4214a8-8ae6-444d-a381-6bc5d029d7c5",
  "pod": "influx-central-full-restore-20261010-v2-cvhtn",
  "podUID": "38d5319b-887e-4f1f-be5f-cd59ac9c0ba5",
  "activeDeadlineSeconds": 3600,
  "backoffLimit": 0,
  "nativeRestoreQualified": false,
  "completeParityQualified": false,
  "originalAttemptTerminal": "Failed",
  "originalAttemptEvidence": "/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-ceph-closeout-and-full-attempt1",
  "correctedEvidenceDestination": "/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-influx-central-full-raw-v2",
  "exportSessionID": 5301,
  "originalDailyCronUID": "2be621dc-860a-414b-aa4f-49086911aeed",
  "originalDailyCronSuspended": true,
  "nextGate": "Same corrected Job actual terminal status, complete parity and verified export; preserve historical full subtree before guarded daily resumption"
}
```

## Corrected attempt terminal result

The same corrected Job fails after the comparison reaches its 3,300-second deadline. All 37
completed windows match, including the main bucket through June 8. The remaining captured
prefix and other buckets are not qualified. This is a fixture deadline failure, not evidence of
a node outage or data mismatch. No replacement restore is launched.

The first evidence stream ends early. The host rejects its truncated tar despite remote exit
zero. Preserve that partial artifact. A bounded recovery reads the missing files in 8 MiB
chunks under the same Pod UID. Every one of the 78 raw files then passes native inventory hash
and size checks. Every completed-window CSV receipt matches. The original Pod handoff is
released only after private publication. Full comparison remains false.

Verified raw files and export inventory:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-influx-central-full-raw-v2-recovered-partial/files`.
The parent export receipt records 827,143,730 bytes and `comparisonVerified: false`. Historical
full preservation and guarded daily resumption remain open. Keep the daily schedule suspended.
Retained windows can inform a bounded remaining-range plan. Do not repeat the completed
full-history reads or diagnose infrastructure without a concrete current failure.
