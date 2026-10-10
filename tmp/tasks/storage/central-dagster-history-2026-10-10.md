# Retained Central Dagster history inventory

The retained Central claim remains part of the recovery scope. This slice obtains a bounded
read-only inventory before selecting historical files for recovery. It preserves current West
files, East copies, original claims, and the paused consumer settings. Metadata overlap alone
does not qualify complete content or full legacy recovery.

## Scope and controls

The reader mounts `map-dagster-data-v6`, `map-dagster-data-west-v1`, and
`map-dagster-artifacts-east-v1` read-only. It uses the maintained pinned Python probe image and
West compute with the Dagster artifact exclusion. It has no API token or credential reference.
Only disposable evidence storage is writable. Original claim identities and specifications are
checked before creation.

The worker attempts complete Central enumeration before corresponding West and East-current
lookups. It records names, sizes, timestamps, and entry types. Central enumeration does not
recurse through directory links. Destination lookups can traverse linked parent directories.
They do not prove destination containment. The worker does not open a database, write a source
file, or copy content into production. Missing corresponding paths are candidates for
reconciliation. They do not establish that content is absent from other destination paths or
retained versions.

## Original attempt and direct correction

The first reader mounts all three claims and starts Central enumeration. Its original Job UID
is `2108797e-40cb-4a95-8a5c-58f4122b1b08`. Its Pod exits 1 at 15:00:18 UTC after rejecting a
nonregular entry. The error omits the entry name. No complete inventory or handoff qualifies.
The retained native result is terminal failure, not an observation timeout or diagnosed outage.

The corrected Central enumeration records nonregular names, types, and link targets without
following their final component. A distinct immutable ConfigMap and Job preserve the original
attempt. All source mounts remain read-only. The fixed Job deadline is 750 seconds with zero
retries. Each root has a 180-second configured enumeration limit. Verified artifact handoff has
its own two-minute limit. The corrected Job UID is `bb2c218b-28f9-44f9-9b8e-a8d084a7f763`.

## Verification and remaining work

The private synthetic fixture passes complete Central selection, exact names with spaces and
newlines, missing destination paths, unchanged source bytes, and safe nonregular-entry capture.
Syntax, source-claim guards, and both server admission checks pass. The corrected native Pod
identity, pinned image, token prohibition, and read-only mounts match. All 52 original claim
identities and specifications remain intact after the first attempt.

The corrected Job reaches its fixed deadline at 15:16:08 UTC. Its native Failed condition
records DeadlineExceeded at 15:16:39 UTC under the original UID. The final Pod query returns no
Pods. A log request returns NotFound, so no final container exit code qualifies. No complete
inventory or handoff qualifies. Full source content hashes, safe destination containment,
destination comparison, recovery of missing history, and verified counts remain open. Preserve
the original failed resources until their evidence is archived. Do not start a node or service
investigation from this inventory result.

One bounded summary observation expires while the corrected Job remains active under its
original UID. This is not terminal failure and does not authorize a restart. A separate scratch
capture retains a compressed metadata prefix with 8,239 complete JSON records. Its 218,277
bytes pass an independent local readback against the remote SHA-256. The gzip stream is
incomplete. These records are a verified partial artifact, not a complete inventory or a
source-content hash.

Repository lint stops on the concurrent sensor notebook README's formatting. Its active
notebook task owns that gate. The owned record passes scoped Markdown and prose checks. No
aggregate pass is claimed. Neither reader is restarted. Retain the terminal receipts and
verified prefix. Defer full reconciliation within its existing task until a bounded method can
qualify complete coverage and destination containment. This checkpoint closes the reader
attempt, not full history recovery.

Owned repository changes are this dated record, the selected TODO row, and one changelog
bullet. The worker, immutable manifests, baselines, and private native receipts are under
`/tmp/ihv-central-dagster-history-20261010/`. Concurrent notebook work and earlier closeouts
remain outside the slice.

Retained evidence destination:
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-central-dagster-history-inventory/`.

## Terminal reader closeout

Both failed reader attempts are archived before cleanup. Independent local readback verifies
all archived byte lengths and hashes. Cleanup checks each original Job UID, terminal reason,
original Pod identity when present, and immutable ConfigMap UID and payload. UID-guarded
foreground deletion removes only those two temporary Jobs and ConfigMaps. Fresh absence checks
pass for both original Jobs, Pods, and ConfigMaps. No source claim or consumer is changed.
Neither attempt is restarted. Both review axes clear the corrected scope and cleanup controls.

The terminal companion is
`/Users/josephording/Downloads/ihv-health-evidence/2026-10-10-central-dagster-history-inventory-terminal/`.
It contains 108 files and 30,824,645 bytes. Its inventory SHA-256 is
`81f457df17680c637dfef160fe747af43b9fc1eb873e681320399685847fe032`. This archive precedes
cleanup. The final companion retains cleanup and review receipts.
